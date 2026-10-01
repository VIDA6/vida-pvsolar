# API examples

## Parse a PVsyst PAN/OND/PRJ/SIT/VCx text file

```json
POST /v1/pvsyst/parse-text
{
  "filename": "module.PAN",
  "content_text": "PVObject_=pvModule\n  Manufacturer=Example\n  Model=X1\n  PNom=620\n"
}
```

## Fit a roof plane

```json
POST /v1/roof/fit-plane
{
  "points": [
    {"x":0,"y":0,"z":10},
    {"x":10,"y":0,"z":10},
    {"x":0,"y":10,"z":0},
    {"x":10,"y":10,"z":0}
  ]
}
```

## Pack modules in a WGS84 roof polygon

```json
POST /v1/layout/pack
{
  "crs":"EPSG:4326",
  "boundary":{"type":"Polygon","coordinates":[[[52.3659,36.3434],[52.3662,36.3434],[52.3662,36.3437],[52.3659,36.3437],[52.3659,36.3434]]]},
  "exclusions":[],
  "setback_m":0.5,
  "module":{"width_m":1.134,"height_m":2.382,"gap_x_m":0.02,"gap_y_m":0.02,"footprint_rotation_deg":90}
}
```

`footprint_rotation_deg` is the module footprint long-axis orientation clockwise from north. It is deliberately not called module-plane azimuth because those are not always the same physical quantity.

## Ridge forecast

```json
POST /v1/forecast/ridge
{
  "feature_names":["ghi","temp_c","cloud_pct"],
  "alpha":1,
  "train":[
    {"features":[800,25,10],"target":5100},
    {"features":[500,20,40],"target":3000},
    {"features":[200,15,80],"target":900}
  ],
  "predict":[{"features":[700,24,20]}]
}
```

## Normalize telemetry

```json
POST /v1/telemetry/normalize
{
  "vendor":"generic",
  "payload":{"pac":4500,"soc":72,"frequency":50.02}
}
```

For reliable production integrations, send an explicit `mapping` object instead of relying on aliases.
