"""Bounded internal-flash JSONL queue; only actual cell transitions are stored."""
import os
import ujson

QUEUE_PATH = "bts_pending.jsonl"
OFFSET_PATH = "bts_pending.offset"
STATE_PATH = "bts_cell_state.json"
MAX_QUEUE_BYTES = 512 * 1024


def _read_json(path, default):
    try:
        with open(path, "r") as src:
            return ujson.loads(src.read())
    except (OSError, ValueError):
        return default


def _atomic_json(path, value):
    temp, backup = path + ".new", path + ".bak"
    with open(temp, "w") as out:
        out.write(ujson.dumps(value))
        out.flush()
    try:
        os.remove(backup)
    except OSError:
        pass
    try:
        os.rename(path, backup)
    except OSError:
        pass
    os.rename(temp, path)
    try:
        os.remove(backup)
    except OSError:
        pass


class BTSFlashQueue:
    def __init__(self):
        self.last_cells = _read_json(STATE_PATH, {})
        print("BTS flash queue ready; max bytes:", MAX_QUEUE_BYTES)

    @staticmethod
    def cell_key(record):
        values = [record.get(field) for field in ("mcc", "mnc", "lac", "cellid")]
        if any(value is None or value == "" for value in values):
            return None
        if values[3] == 0 or values[3] == "0":
            return None
        return "|".join(str(value) for value in values)

    def is_same_cell(self, device, key):
        return self.last_cells.get(device) == key

    def remember_cell(self, device, key):
        if key is None or self.is_same_cell(device, key):
            return
        updated = dict(self.last_cells)
        updated[device] = key
        _atomic_json(STATE_PATH, updated)
        self.last_cells = updated

    def append_transition(self, device, key, payload):
        if key is None:
            return True
        line = payload + "\n"
        try:
            current = os.stat(QUEUE_PATH)[6]
        except OSError:
            current = 0
        if current + len(line) > MAX_QUEUE_BYTES:
            print("BTS flash queue full")
            return False
        try:
            with open(QUEUE_PATH, "a") as out:
                out.write(line)
                out.flush()
            self.remember_cell(device, key)
            return True
        except Exception as exc:
            print("BTS flash queue write failed:", exc)
            return False

    def flush_one(self, publish, topic_prefix="bts"):
        try:
            size = os.stat(QUEUE_PATH)[6]
        except OSError:
            return True
        offset = _read_json(OFFSET_PATH, 0)
        if not isinstance(offset, int) or offset < 0:
            offset = 0
        if offset >= size:
            try:
                os.remove(QUEUE_PATH)
            except OSError:
                pass
            try:
                os.remove(OFFSET_PATH)
            except OSError:
                pass
            return True
        try:
            with open(QUEUE_PATH, "r") as src:
                src.seek(offset)
                first = src.readline()
                next_offset = src.tell()
        except Exception as exc:
            print("BTS queue read failed:", exc)
            return False
        if not first:
            return False
        first = first.strip()
        if first:
            try:
                record = ujson.loads(first)
                device = record.get("device", "")
                if not publish(topic_prefix + "/" + str(device) + "/location", first):
                    return False
            except Exception as exc:
                print("BTS queue record invalid; skipping:", exc)
        try:
            _atomic_json(OFFSET_PATH, next_offset)
        except Exception as exc:
            print("BTS queue cursor update failed:", exc)
            return False
        if next_offset >= size:
            try:
                os.remove(QUEUE_PATH)
            except OSError:
                pass
            try:
                os.remove(OFFSET_PATH)
            except OSError:
                pass
        return True
