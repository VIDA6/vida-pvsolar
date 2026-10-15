---
name: solar-geotiff-raster-engine
description: Read and validate georeferenced Solar API GeoTIFF layers for DSM, RGB, mask, flux and hourly shade workflows.
---
# GeoTIFF / Raster Intelligence

For every raster record:
- CRS
- affine transform
- pixel size
- bounds
- width/height
- nodata
- band count
- units/semantic meaning
- imagery/source date where available

Never resize a raster without preserving/recomputing georeferencing.
Never overlay by pixel index alone when transforms/CRS differ.

## Solar layers
Handle conceptually:
- DSM
- RGB
- mask
- annual flux
- monthly flux
- hourly shade

Use nearest-neighbor for categorical masks.
For continuous layers use an interpolation method appropriate to the calculation and document it.

Preserve original source rasters and derive analysis rasters separately.
