from app.platform.foundations import Connection, Topology, TopologyComponent
from app.platform.package import traceable_boq


def _topology() -> Topology:
    return Topology(
        components=[
            TopologyComponent(
                instance_id="PV-MODULE-BANK-01",
                kind="MODULE",
                quantity=24,
                power_kw=13.2,
            ),
            TopologyComponent(
                instance_id="STR-01",
                kind="STRING",
                quantity=2,
                voltage_v=480.0,
            ),
            TopologyComponent(
                instance_id="INV-03",
                kind="INVERTER",
                quantity=1,
                power_kw=10.0,
                voltage_v=400.0,
            ),
            TopologyComponent(
                instance_id="CAB-DC-01",
                kind="CABLE",
                quantity=2,
                length_m=30.0,
            ),
            TopologyComponent(
                instance_id="TR-01",
                kind="TRANSFORMER",
                quantity=1,
                power_kw=630.0,
            ),
            TopologyComponent(
                instance_id="BESS-01",
                kind="BATTERY",
                quantity=1,
                power_kw=5.0,
            ),
            TopologyComponent(
                instance_id="PCS-01",
                kind="PCS",
                quantity=1,
                power_kw=5.0,
            ),
        ],
        connections=[
            Connection(from_id="PV-MODULE-BANK-01", to_id="STR-01", circuit="DC"),
            Connection(from_id="STR-01", to_id="CAB-DC-01", circuit="DC"),
            Connection(from_id="CAB-DC-01", to_id="INV-03", circuit="DC"),
            Connection(from_id="BESS-01", to_id="PCS-01", circuit="DC"),
            Connection(from_id="INV-03", to_id="TR-01", circuit="LV_AC"),
            Connection(from_id="PCS-01", to_id="TR-01", circuit="LV_AC"),
        ],
    )


def test_traceable_boq_preserves_equipment_identity_without_inventing_quantities():
    rows = traceable_boq(_topology())
    by_id = {row["instance_id"]: row for row in rows}

    assert by_id["INV-03"] == {
        "instance_id": "INV-03",
        "kind": "INVERTER",
        "quantity": 1,
        "unit": "each",
    }
    assert by_id["TR-01"] == {
        "instance_id": "TR-01",
        "kind": "TRANSFORMER",
        "quantity": 1,
        "unit": "each",
    }
    assert by_id["BESS-01"]["unit"] == "each"

    # Cable quantity remains explicit length * explicit cable count.
    assert by_id["CAB-DC-01"] == {
        "instance_id": "CAB-DC-01",
        "kind": "CABLE",
        "quantity": 60.0,
        "unit": "m",
    }

    # STRING is a logical topology construct, not a purchased installed item.
    assert "STR-01" not in by_id

    # No anonymous replacement ID is generated for the inverter.
    assert list(key for key in by_id if key == "INV-03") == ["INV-03"]
