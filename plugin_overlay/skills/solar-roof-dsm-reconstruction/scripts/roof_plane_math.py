#!/usr/bin/env python3
from math import sqrt, atan, atan2, degrees

def plane_pitch_azimuth(a, b):
    """
    Plane z = a*x + b*y + c
    x=east, y=north.
    Returns pitch degrees and downslope azimuth clockwise from north.
    """
    s=sqrt(a*a+b*b)
    pitch=degrees(atan(s))
    # downslope horizontal gradient is (-a,-b)
    east=-a
    north=-b
    az=(degrees(atan2(east,north))+360.0)%360.0
    return {"pitch_deg":pitch,"downslope_azimuth_deg":az}
