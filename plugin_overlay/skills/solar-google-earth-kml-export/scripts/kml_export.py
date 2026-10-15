#!/usr/bin/env python3
from __future__ import annotations
from xml.etree.ElementTree import Element, SubElement, ElementTree
from pathlib import Path
import zipfile

KML_NS="http://www.opengis.net/kml/2.2"

def _coord_text(coords):
    return " ".join(f"{float(lon):.8f},{float(lat):.8f},{float(alt):.3f}" for lon,lat,alt in coords)

def make_kml(project_name, polygons=None, points=None, lines=None, output="engineering-layout.kml"):
    polygons=polygons or []
    points=points or []
    lines=lines or []

    kml=Element("kml", xmlns=KML_NS)
    doc=SubElement(kml,"Document")
    SubElement(doc,"name").text=project_name

    for item in polygons:
        pm=SubElement(doc,"Placemark")
        SubElement(pm,"name").text=item.get("name","Polygon")
        poly=SubElement(pm,"Polygon")
        SubElement(poly,"altitudeMode").text=item.get("altitudeMode","absolute")
        outer=SubElement(poly,"outerBoundaryIs")
        ring=SubElement(outer,"LinearRing")
        coords=list(item["coordinates"])
        if coords and coords[0]!=coords[-1]:
            coords.append(coords[0])
        SubElement(ring,"coordinates").text=_coord_text(coords)

    for item in points:
        pm=SubElement(doc,"Placemark")
        SubElement(pm,"name").text=item.get("name","Point")
        p=SubElement(pm,"Point")
        SubElement(p,"coordinates").text=_coord_text([item["coordinate"]])

    for item in lines:
        pm=SubElement(doc,"Placemark")
        SubElement(pm,"name").text=item.get("name","Line")
        ls=SubElement(pm,"LineString")
        SubElement(ls,"coordinates").text=_coord_text(item["coordinates"])

    path=Path(output)
    ElementTree(kml).write(path,encoding="utf-8",xml_declaration=True)
    return path

def make_kmz(kml_path, kmz_path=None):
    kml_path=Path(kml_path)
    kmz_path=Path(kmz_path or kml_path.with_suffix(".kmz"))
    with zipfile.ZipFile(kmz_path,"w",zipfile.ZIP_DEFLATED) as z:
        z.write(kml_path,arcname="doc.kml")
    return kmz_path
