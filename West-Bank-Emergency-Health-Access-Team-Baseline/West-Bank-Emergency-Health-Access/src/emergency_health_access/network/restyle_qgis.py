"""Apply a muted, readable palette to the existing QGIS network review project."""
import os
from pathlib import Path

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
from qgis.core import (QgsApplication, QgsFillSymbol, QgsLineSymbol,
                      QgsMarkerSymbol, QgsProject)

GIS = Path(__file__).resolve().parents[3] / 'data' / 'qgis'
PROJECT = GIS / 'West_Bank_Emergency_Access_Network_Review.qgz'
app = QgsApplication([], False)
app.initQgis()
project = QgsProject.instance()
if not project.read(str(PROJECT)):
    raise RuntimeError('Could not open QGIS project')


def find(name, geometry_type=None):
    matches = [layer for layer in project.mapLayers().values()
               if layer.name() == name and (geometry_type is None or layer.geometryType() == geometry_type)]
    if len(matches) != 1:
        raise RuntimeError(f'Expected one layer {name}/{geometry_type}, found {len(matches)}')
    return matches[0]


def show(layer, visible):
    project.layerTreeRoot().findLayer(layer.id()).setItemVisibilityChecked(visible)


def line(layer, color, width, visible=True, style='solid'):
    layer.renderer().setSymbol(QgsLineSymbol.createSimple({
        'line_color': color, 'line_width': str(width), 'line_style': style}))
    show(layer, visible)


def point(layer, color, size, visible=True, marker='circle'):
    layer.renderer().setSymbol(QgsMarkerSymbol.createSimple({
        'name': marker, 'color': color, 'size': str(size),
        'outline_color': '#F7F9F8', 'outline_width': '0.12'}))
    show(layer, visible)


# One quiet network layer prevents 3 overlapping copies from appearing red/pink/orange.
line(find('West_Bank_Road_Network_OSM_Derived_PRCS'), '#617B80', 0.18)
line(find('West_Bank_Roads_Singleparts'), '#617B80', 0.18, False)
line(find('West_Bank_Roads_UTM36N'), '#617B80', 0.18, False)
line(find('West_Bank_Road_Components_Lines'), '#544E96', 0.55, False)
line(find('Disconnected road components - review'), '#514A91', 0.55)
line(find('Roads_Speed_Review'), '#745C82', 0.45)

obstacles = 'West_Bank_Access_Obstacles_and_Closures_Dated'
line(find(obstacles, 1), '#765D70', 0.23)
point(find(obstacles, 0), '#765D70', 0.85, marker='triangle')
point(find('West_Bank_Community_Points_and_Population_2017'), '#428273', 0.85)
point(find('West_Bank_Health_Facilities_Master'), '#20858A', 1.2, False, marker='cross')
point(find('Facility candidates - unverified'), '#087F87', 1.6)
point(find('Nodes beyond 30 min - provisional'), '#846D9B', 0.9, False)

boundary = find('West_Bank_Community_Census_Boundaries_2017')
fill = QgsFillSymbol.createSimple({
    'color': '#C7D6D1', 'outline_color': '#9AAEA9',
    'outline_width': '0.10', 'style': 'solid'})
fill.setOpacity(0.45)
boundary.renderer().setSymbol(fill)
show(boundary, True)

if not project.write():
    raise RuntimeError('Could not save QGIS project')
print(f'Saved {PROJECT}')
