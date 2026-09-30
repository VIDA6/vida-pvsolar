from app.services.roof import fit_plane, pack_modules
from app.services.pvsyst import parse
from app.services.forecast import ridge_forecast
from app.services.kml import feature_collection_to_kml


def test_plane_fit_north_downslope():
    pts = [
        {"x":0,"y":0,"z":0}, {"x":10,"y":0,"z":0},
        {"x":0,"y":10,"z":-10}, {"x":10,"y":10,"z":-10},
    ]
    out = fit_plane(pts)
    assert abs(out["tilt_deg"] - 45) < 1e-6
    assert abs(out["downslope_azimuth_deg"] - 0) < 1e-6


def test_pvsyst_pan_parse():
    text = "Manufacturer=Vida\nModel=X\nPNom=620\nVoc=52.1\nVmp=46.4\n"
    out = parse("x.PAN", text)
    assert out["normalized"]["module"]["p_nom_w"] == 620


def test_metric_layout():
    boundary = {"type":"Polygon","coordinates":[[[0,0],[10,0],[10,10],[0,10],[0,0]]]}
    out = pack_modules(boundary, [], "metric", 1, 2, 0, 0, 0, 0, 1000)
    assert out["summary"]["panel_count"] == 50


def test_ridge():
    train = [
        {"features":[1,0],"target":2},
        {"features":[2,0],"target":4},
        {"features":[3,0],"target":6},
    ]
    pred = ridge_forecast(train, [{"features":[4,0],"target":None}], 0.0001)
    assert 7.5 < pred["predictions"][0] < 8.5


def test_kml():
    fc = {"type":"FeatureCollection","features":[{"type":"Feature","properties":{"name":"A"},"geometry":{"type":"Point","coordinates":[52,36]}}]}
    s = feature_collection_to_kml("x", fc)
    assert "<kml" in s and "52.00000000,36.00000000" in s
