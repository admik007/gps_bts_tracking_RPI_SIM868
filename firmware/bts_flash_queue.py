"""Bounded internal-flash JSONL queue; only actual cell transitions are stored."""
import os
import ujson

QUEUE_PATH = "bts_pending.jsonl"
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
        self._recover_queue()
        print("BTS flash queue ready; max bytes:", MAX_QUEUE_BYTES)

    def _recover_queue(self):
        try:
            os.stat(QUEUE_PATH)
            return
        except OSError:
            pass
        for suffix in (".new", ".bak"):
            try:
                os.rename(QUEUE_PATH + suffix, QUEUE_PATH)
                return
            except OSError:
                pass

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
        if self.is_same_cell(device, key):
            return
        updated = dict(self.last_cells)
        updated[device] = key
        _atomic_json(STATE_PATH, updated)
        self.last_cells = updated

    def append_transition(self, device, key, payload):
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

    def flush_one(self, publish):
        try:
            src = open(QUEUE_PATH, "r")
        except OSError:
            return True
        first = src.readline()
        if not first:
            src.close()
            try:
                os.remove(QUEUE_PATH)
            except OSError:
                pass
            return True
        first = first.strip()
        if first:
            try:
                record = ujson.loads(first)
                device = record.get("device", "")
                if not publish("bts/" + str(device) + "/location", first):
                    src.close()
                    return False
            except Exception as exc:
                print("BTS queue record invalid; dropping:", exc)
        temp, backup = QUEUE_PATH + ".new", QUEUE_PATH + ".bak"
        try:
            with open(temp, "w") as out:
                while True:
                    line = src.readline()
                    if not line:
                        break
                    out.write(line)
                out.flush()
        finally:
            src.close()
        try:
            os.remove(backup)
        except OSError:
            pass
        try:
            os.rename(QUEUE_PATH, backup)
        except OSError:
            pass
        os.rename(temp, QUEUE_PATH)
        try:
            os.remove(backup)
        except OSError:
            pass
        return True
