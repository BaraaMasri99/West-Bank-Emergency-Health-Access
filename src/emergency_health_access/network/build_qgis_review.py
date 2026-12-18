"""Create persistent review layers and a derived QGIS project without editing source data."""
import csv
import os
from pathlib import Path

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
from qgis.PyQt.QtCore import QVariant
from qgis.core import (QgsApplication, QgsFeature, QgsField, QgsGeometry,
                      QgsMarkerSymbol, QgsPointXY, QgsProject, QgsVectorFileWriter,
                      QgsVectorLayer, QgsLineSymbol)

APP = Path(__file__).resolve().parents[3]
GIS = APP / 'data' / 'qgis'
ROAD = APP / 'data' / 'processed' / 'road_network'
BASE = ROAD / 'review'
app = QgsApplication([], False)
app.initQgis()


def point_layer(name, crs, fields, records, make_xy):
    layer = QgsVectorLayer(f'Point?crs={crs}', name, 'memory')
    layer.dataProvider().addAttributes([QgsField(k, t) for k, t in fields])
    layer.updateFields()
    features = []
    for record in records:
        xy = make_xy(record)
        feature = QgsFeature(layer.fields())
        feature.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(*xy)))
        feature.setAttributes([record[k] for k, _ in fields])
        features.append(feature)
    layer.dataProvider().addFeatures(features)
    layer.updateExtents()
    return layer


with (BASE / 'facility_network_snap_audit.csv').open(encoding='utf-8-sig', newline='') as f:
    candidates = [r for r in csv.DictReader(f) if r['review_status'] == 'candidate_needs_review']
candidate_records = [dict(facility_id=r['facility_id'], facility_class=r['facility_class'],
                          snap_m=float(r['candidate_snap_distance_m']),
                          x=float(r['longitude']), y=float(r['latitude'])) for r in candidates]
facilities = point_layer('Facility candidates - unverified', 'EPSG:4326',
                         [('facility_id', QVariant.String), ('facility_class', QVariant.String), ('snap_m', QVariant.Double)],
                         candidate_records, lambda r: (r['x'], r['y']))

gpkg = ROAD / 'West_Bank_Network_Review_Layers.gpkg'
temporary_gpkg = ROAD / 'West_Bank_Network_Review_Layers.tmp.gpkg'
if temporary_gpkg.exists():
    raise RuntimeError(f'Temporary review output already exists: {temporary_gpkg}')
options = QgsVectorFileWriter.SaveVectorOptions()
options.driverName = 'GPKG'
options.layerName = 'facility_candidates'
options.actionOnExistingFile = QgsVectorFileWriter.CreateOrOverwriteFile
error, message, _, _ = QgsVectorFileWriter.writeAsVectorFormatV3(
    facilities, str(temporary_gpkg), QgsProject.instance().transformContext(), options)
if error != QgsVectorFileWriter.NoError:
    raise RuntimeError(message)
temporary_gpkg.replace(gpkg)

project = QgsProject.instance()
if not project.read(str(GIS / 'West_Bank_Emergency_Access_Review.qgz')):
    raise RuntimeError('Could not read source QGIS project')
for layer in list(project.mapLayers().values()):
    if layer.providerType() == 'memory' and layer.featureCount() == 0:
        project.removeMapLayer(layer.id())

layer = QgsVectorLayer(f'{gpkg}|layername=facility_candidates',
                       'Facility candidates - unverified', 'ogr')
if not layer.isValid():
    raise RuntimeError('Invalid review layer: facility_candidates')
layer.renderer().setSymbol(QgsMarkerSymbol.createSimple({'name':'circle','color':'#1F77B4',
                                                           'outline_color':'white','outline_width':'0.15','size':'1.8'}))
project.addMapLayer(layer)

components = QgsVectorLayer(f'{ROAD / "West_Bank_Road_Components_Lines.gpkg"}|subset="comp" <> 1',
                            'Disconnected road components - review', 'ogr')
if not components.isValid() or components.featureCount() != 406:
    raise RuntimeError('Disconnected review layer count mismatch')
components.renderer().setSymbol(QgsLineSymbol.createSimple({'line_color':'#7B3294','line_width':'0.5'}))
project.addMapLayer(components)

project_file = GIS / 'West_Bank_Emergency_Access_Network_Review.qgz'
project.setFileName(str(project_file))
if not project.write():
    raise RuntimeError('Could not write review QGIS project')
print(f'project={project_file} candidates={len(candidates)} disconnected_segments={components.featureCount()}')
