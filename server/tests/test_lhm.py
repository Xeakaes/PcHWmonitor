import httpx

from schema import StatusMessage
from adapters.lhm import LhmAdapter, _hardware_nodes

FIXTURE = None


def _load_fixture() -> dict:
    global FIXTURE
    if FIXTURE is None:
        import json
        from pathlib import Path

        FIXTURE = json.loads((Path(__file__).resolve().parent / "fixtures" / "lhm_sample.json").read_text())
    return FIXTURE


class _FakeTransport(httpx.BaseTransport):
    def __init__(self, payload: dict | None, error: bool = False):
        self.payload = payload
        self.error = error

    def handle_request(self, request):
        if self.error:
            raise httpx.ConnectError("connection refused")
        return httpx.Response(200, json=self.payload, request=request)


def _adapter(payload=None, error=False) -> LhmAdapter:
    client = httpx.Client(transport=_FakeTransport(payload, error), base_url="http://lhm")
    return LhmAdapter(lhm_url="http://lhm/data.json", http_client=client)


def test_lhm_maps_all_sensors():
    msg: StatusMessage = _adapter(_load_fixture()).fetch()

    assert msg.available is True
    assert msg.error is None
    assert msg.cpu is not None
    assert msg.cpu.name == "Intel Core i7-13700K"
    assert msg.cpu.tempC == 61.2
    assert msg.cpu.usagePct == 34.5
    assert msg.cpu.clockMhz == 5100.0
    assert msg.cpu.powerW == 125.0
    assert msg.cpu.loads == [12.3, 45.2, 33.1, 67.4]

    assert msg.gpu is not None
    assert msg.gpu.name == "NVIDIA GeForce RTX 4070"
    assert msg.gpu.tempC == 71.4
    assert msg.gpu.hotspotC == 84.1
    assert msg.gpu.usagePct == 78.3
    assert msg.gpu.vramUsedMb == 6112.0
    assert msg.gpu.vramTotalMb == 12288.0
    assert msg.gpu.coreClockMhz == 2745.0
    assert msg.gpu.memClockMhz == 10500.0
    assert msg.gpu.powerW == 182.0
    assert msg.fps is None

    assert msg.ram is not None
    assert msg.ram.usedGb == 11.2
    assert msg.ram.totalGb == 32.0
    assert msg.ram.usagePct == 35.0
    assert msg.ram.clockMhz == 3600.0

    assert msg.pc is not None
    assert msg.pc.name is not None
    assert msg.pc.source == "librehardwaremonitor"


def test_lhm_amd_zen_sensor_names():
    # AMD Zen sensor names per LHM 0.9.6 (Amd17Cpu.cs): Core (Tctl/Tdie) temp,
    # Package power, Core #N clocks. No real AMD hardware; fixture evidence only.
    payload = {
        "Identifier": "/lhm",
        "Text": "LibreHardwareMonitor",
        "Children": [
            {
                "Identifier": "/lhm/cpu/0",
                "Text": "AMD Ryzen 7 7700X",
                "HardwareType": "Cpu",
                "Children": [
                    { "Text": "Core (Tctl/Tdie)", "SensorType": "Temperature", "Value": 65.5 },
                    { "Text": "Package", "SensorType": "Power", "Value": 88.0 },
                    { "Text": "Core #0", "SensorType": "Clock", "Value": 4200.0 },
                    { "Text": "Core #1", "SensorType": "Clock", "Value": 4150.0 },
                    { "Text": "Core #2", "SensorType": "Clock", "Value": 4300.0 },
                    { "Text": "Core #3", "SensorType": "Clock", "Value": 4100.0 },
                ],
            }
        ],
    }
    msg = _adapter(payload).fetch()

    assert msg.available is True
    assert msg.error is None
    assert msg.cpu is not None
    assert msg.cpu.name == "AMD Ryzen 7 7700X"
    assert msg.cpu.tempC == 65.5
    assert msg.cpu.powerW == 88.0
    assert msg.cpu.clockMhz == 4300.0


def test_lhm_unavailable_on_transport_error():
    msg = _adapter(error=True).fetch()
    assert msg.available is False
    assert msg.error is not None
    assert msg.cpu is None and msg.gpu is None and msg.ram is None


def test_lhm_handles_missing_sensors_gracefully():
    payload = _load_fixture()
    cpu_node = payload["Children"][0]
    cpu_node["Children"] = [c for c in cpu_node["Children"] if c["Text"] != "CPU Package"]
    msg = _adapter(payload).fetch()
    assert msg.available is True
    assert msg.cpu is not None
    assert msg.cpu.tempC == 63.8
    assert msg.cpu.usagePct == 34.5


def test_parse_collects_fan_sensors():
    from schema import FanInfo

    adapter = LhmAdapter(lhm_url="http://x", http_client=object())
    root = {
        "Children": [
            {
                "HardwareId": "/mainboard",
                "HardwareType": "Mainboard",
                "Text": "B450 AORUS",
                "Children": [
                    {
                        "SensorType": "Fan",
                        "Text": "CPU Fan",
                        "Value": 1120.0,
                    },
                    {
                        "SensorType": "Fan",
                        "Text": "Case Fan",
                        "Value": "750 rpm",
                    },
                    {"SensorType": "Temperature", "Text": "System", "Value": 40.0},
                ],
            }
        ]
    }
    fans = adapter._parse_fans(_hardware_nodes(root))
    assert fans is not None
    assert len(fans) == 2
    assert fans[0] == FanInfo(label="CPU Fan", rpm=1120.0)
    assert fans[1] == FanInfo(label="Case Fan", rpm=750.0)


def test_parse_no_fans_returns_none():
    adapter = LhmAdapter(lhm_url="http://x", http_client=object())
    root = {"Children": [{"HardwareId": "/cpu", "Children": []}]}
    assert adapter._parse_fans(_hardware_nodes(root)) is None


def test_loads_drops_nan_core_values():
    from adapters.lhm import _loads

    sensors = [
        {"SensorType": "Load", "Text": "CPU Core #0", "Value": float("nan")},
        {"SensorType": "Load", "Text": "CPU Core #1", "Value": 5.0},
    ]
    assert _loads(sensors) == [5.0]


def test_loads_all_nan_returns_none():
    from adapters.lhm import _loads

    sensors = [
        {"SensorType": "Load", "Text": "CPU Core #0", "Value": float("nan")},
        {"SensorType": "Load", "Text": "CPU Core #1", "Value": float("nan")},
    ]
    assert _loads(sensors) is None


def test_loads_nan_keeps_message_available():
    adapter = LhmAdapter(lhm_url="http://x", http_client=object())
    root = {
        "Children": [
            {
                "Identifier": "/lhm/cpu/0",
                "Text": "Intel Core i7-13700K",
                "HardwareType": "Cpu",
                "Children": [
                    {"SensorType": "Load", "Text": "CPU Total", "Value": 34.5},
                    {"SensorType": "Load", "Text": "CPU Core #0", "Value": float("nan")},
                    {"SensorType": "Load", "Text": "CPU Core #1", "Value": 5.0},
                ],
            }
        ]
    }
    msg = adapter._parse(root)

    assert msg.available is True
    assert msg.error is None
    assert msg.cpu is not None
    assert msg.cpu.loads == [5.0]


def test_parse_drops_non_finite_temp_keeps_available():
    # AMD Tctl can report NaN; a non-finite temp must not reach the message,
    # otherwise json emits invalid strict JSON and the client rejects the
    # whole payload.
    adapter = LhmAdapter(lhm_url="http://x", http_client=object())
    root = {
        "Children": [
            {
                "Identifier": "/lhm/cpu/0",
                "Text": "AMD Ryzen 7 7700X",
                "HardwareType": "Cpu",
                "Children": [
                    {"SensorType": "Temperature", "Text": "Core (Tctl/Tdie)", "Value": float("nan")},
                    {"SensorType": "Temperature", "Text": "Core (Tctl/Tdie)", "Value": float("inf")},
                ],
            }
        ]
    }
    msg = adapter._parse(root)

    assert msg.available is True
    assert msg.error is None
    assert msg.cpu is not None
    assert msg.cpu.tempC is None
