"""Open BTS-TRACKING AP and non-blocking JSONL TCP receiver."""
import network
import socket
import ujson
import config
import mqtt
from bts_flash_queue import BTSFlashQueue

AP_SSID = getattr(config, "BTS_AP_SSID", "BTS-TRACKING")
AP_IP = getattr(config, "BTS_AP_IP", "192.168.4.1")
TCP_PORT = getattr(config, "BTS_TCP_PORT", 5000)
MAX_LINE_BYTES = 2048


class BTSReceiver:
    def __init__(self):
        self.ap = None
        self.server = None
        self.clients = []
        self.queue = BTSFlashQueue()
        self.started = False

    def start(self):
        try:
            try:
                network.WLAN(network.STA_IF).active(False)
            except Exception:
                pass
            self.ap = network.WLAN(network.AP_IF)
            self.ap.active(False)
            self.ap.config(essid=AP_SSID, security=0)
            self.ap.active(True)
            self.ap.ifconfig((AP_IP, "255.255.255.0", AP_IP, AP_IP))
            self.server = socket.socket()
            self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server.bind(("0.0.0.0", TCP_PORT))
            self.server.listen(4)
            self.server.settimeout(0)
            self.started = True
            print("BTS AP active:", AP_SSID, self.ap.ifconfig())
            print("BTS TCP listening on", TCP_PORT)
            return True
        except Exception as exc:
            print("BTS AP/TCP start failed:", exc)
            return False

    @staticmethod
    def _attach_gps(record, point, network_info):
        valid = bool(point.get("valid", False))
        record["date"] = point.get("date", "")
        record["ts"] = point.get("ts", "")
        record["time"] = None
        record["lat"] = point.get("lat") if valid else None
        record["lon"] = point.get("lon") if valid else None
        record["spd"] = point.get("spd") if valid else None
        record["dir"] = point.get("dir") if valid else None
        record["alt"] = point.get("alt") if valid else None
        record["sat"] = point.get("sat") if valid else None
        record["gps_valid"] = valid
        record["csq"] = network_info.get("csq", 0)
        record["creg"] = network_info.get("creg", 0)
        record["cgatt"] = network_info.get("cgatt", 0)
        return record

    def _publish_or_queue(self, record, mqtt_ok):
        device = str(record["device"])
        key = self.queue.cell_key(record)
        payload = ujson.dumps(record)
        topic = "bts/" + device + "/location"
        if mqtt_ok:
            if mqtt.mqtt_publish_qos1(topic, payload):
                self.queue.remember_cell(device, key)
                return True, True
            if self.queue.is_same_cell(device, key):
                return True, False
            if self.queue.append_transition(device, key, payload):
                return True, False
            return False, False
        if self.queue.is_same_cell(device, key):
            return True, False
        if self.queue.append_transition(device, key, payload):
            return True, False
        return False, False

    def _handle_line(self, client, raw, point, network_info, mqtt_ok):
        try:
            record = ujson.loads(raw.decode("utf-8"))
            if not isinstance(record, dict) or not record.get("device"):
                raise ValueError("missing device")
            record = self._attach_gps(record, point, network_info)
            accepted, mqtt_state = self._publish_or_queue(record, mqtt_ok)
            client.send(b"OK\n" if accepted else b"ERR full\n")
            return mqtt_state
        except Exception as exc:
            print("BTS record rejected:", exc)
            try:
                client.send(b"ERR invalid\n")
            except Exception:
                pass
            return mqtt_ok

    def poll(self, point, network_info, mqtt_ok):
        if not self.started:
            return mqtt_ok
        try:
            client, address = self.server.accept()
            client.settimeout(0)
            self.clients.append([client, b"", address])
            print("BTS TCP client:", address)
        except OSError:
            pass
        keep = []
        for client, buffer, address in self.clients:
            try:
                data = client.recv(1024)
                if data:
                    buffer += data
                    if len(buffer) > MAX_LINE_BYTES:
                        client.send(b"ERR too long\n")
                        client.close()
                        continue
                    while b"\n" in buffer:
                        raw, buffer = buffer.split(b"\n", 1)
                        if raw.strip():
                            mqtt_ok = self._handle_line(
                                client, raw.strip(), point, network_info, mqtt_ok
                            )
                    keep.append([client, buffer, address])
                else:
                    client.close()
            except OSError:
                keep.append([client, buffer, address])
            except Exception as exc:
                print("BTS TCP client error:", exc)
                try:
                    client.close()
                except Exception:
                    pass
        self.clients = keep
        return mqtt_ok

    def flush(self):
        return self.queue.flush_one(mqtt.mqtt_publish_qos1)
