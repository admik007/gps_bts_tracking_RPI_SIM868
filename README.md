# GPS + BTS Tracking

Combined firmware for the central Telekom Raspberry Pi Pico W + SIM868 + LCD.
The project retains the existing GPS tracker bootloader and SIM868 GNSS/MQTT
implementation, then adds a Wi-Fi AP/TCP receiver for the existing BTS
publisher nodes. The original GPS and BTS repositories are not modified.

## Central node

- SIM868 provides mobile data, MQTT transport and GNSS.
- Pico W creates the open Wi-Fi AP `BTS-TRACKING`.
- TCP JSONL receiver listens on `192.168.4.1:5000`.
- Existing remote Orange/O2/4KA publisher firmware and its JSONL + `OK\n`
  protocol remain unchanged.
- BTS MQTT topic remains `bts/<device>/location`.
- GPS MQTT publishing remains on the existing `gps/<central-id>/location`
  topic and uses the existing SIM868 connection.

## BTS handling

- Sender GPS fields are replaced with the central node's current GPS state.
- Sender-side cell identity and radio measurements remain untouched.
- BTS MQTT publishing uses QoS 1; the TCP `OK\n` response is sent only after
  PUBACK, or after the offline record has been written to internal flash.
- Offline queue is limited to 512 KiB.
- Offline queueing is transition-based: only a changed composite
  `MCC + MNC + LAC + CellID` is stored. Repeated reports for the same cell
  are not stored, even if the vehicle remains parked overnight or the Pico
  reboots. The last cell identity is persisted separately.
- If the cell identity is incomplete, the record is not added to the offline
  queue. When MQTT is online, the received BTS observation is still published.

## Setup

1. Copy `firmware/config.py.example` to `config.py` on the central Pico.
2. Fill in the OTA Wi-Fi and MQTT credentials.
3. Upload the firmware files from `firmware/` to the central Pico.
4. Keep remote publisher settings unchanged: SSID `BTS-TRACKING`,
   host `192.168.4.1`, port `5000`.

## OTA safety

The initial `firmware/manifest.json` intentionally has an empty `files`
object. The integrated firmware has not yet been validated on hardware, so
OTA installation is deliberately disabled until testing is complete and
correct SHA-256 hashes are generated.

## First hardware validation

1. Bootloader / OTA startup and SIM868 modem initialization.
2. SIM868 GNSS fix and unchanged GPS MQTT topic/payload.
3. Open AP visibility and DHCP assignment in `192.168.4.0/24`.
4. Existing BTS publisher connects and receives `OK\n`.
5. BTS MQTT topic/payload and QoS 1 PUBACK.
6. Disable mobile data; verify only actual cell transitions enter flash.
7. Leave a sender stationary; verify no repeated queue growth.
8. Restore mobile data; verify queued records drain in order.
9. Confirm LCD updates and GPS tracking continue during BTS traffic.

**This is an initial integration build, not yet hardware-validated.**
