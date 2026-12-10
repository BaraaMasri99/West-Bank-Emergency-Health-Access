import unittest
from pathlib import Path
import sys
import pandas as pd
import numpy as np
from jsonschema.exceptions import ValidationError
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import shared_preprocessing as shared


def example():
    return dict(locality_type='urban', physician_clinic_available=1,
                health_center_available=0, hospital_available=0, pharmacy_available=1,
                mobile_clinic_available=0, closest_health_facility_distance_km=2.5,
                transport_mode='private_car', estimated_travel_time_minutes=10.0,
                closure_exposure=0, household_size=4, elderly_members=1,
                disabled_members=0, health_insurance=1, income_band='middle')


class FoundationsTests(unittest.TestCase):
    def test_schema_and_derived_feature(self):
        frame = shared.prediction_frame(example())
        self.assertEqual(list(frame.columns), shared.FEATURES)
        self.assertEqual(frame.available_facility_types.iloc[0], 2)

    def test_bad_inputs(self):
        for patch in [dict(elderly_members=5),dict(disabled_members=5),dict(closure_exposure=2),
                      dict(transport_mode='unknown'),dict(estimated_travel_time_minutes=np.inf),
                      dict(closest_health_facility_distance_km=-1),dict(health_access_difficulty=1)]:
            with self.subTest(patch=patch):
                with self.assertRaises((ValueError,ValidationError)):
                    shared.prediction_frame(dict(example(), **patch))
        incomplete=example(); del incomplete['income_band']
        with self.assertRaises(ValidationError): shared.prediction_frame(incomplete)

    def test_stratified_split_reproducible(self):
        data=pd.DataFrame([dict(example(),synthetic_household_id=f'ID{i}',health_access_difficulty=i%2,
                                available_facility_types=2) for i in range(100)])
        train,val,test,manifest=shared.freeze_split(data)
        self.assertEqual((len(train),len(val),len(test)),(70,15,15))
        self.assertTrue(manifest[shared.ID].is_unique)
        self.assertEqual(set(manifest[shared.ID]),set(data[shared.ID]))
        pd.testing.assert_frame_equal(manifest,shared.freeze_split(data)[3])
        self.assertEqual(train[shared.TARGET].mean(),.5)

    def test_train_only_scaler_and_unknown_category(self):
        train=pd.concat([shared.prediction_frame(dict(example(),closest_health_facility_distance_km=x))
                         for x in [1,2,3,4]],ignore_index=True)
        transformer=shared.make_preprocessor().fit(train)
        center=transformer.named_transformers_['numerical'].named_steps['scale'].center_.copy()
        holdout=shared.prediction_frame(dict(example(),closest_health_facility_distance_km=100,locality_type='rural'))
        transformer.transform(holdout)
        np.testing.assert_array_equal(center,transformer.named_transformers_['numerical'].named_steps['scale'].center_)
        self.assertEqual(center[0],2.5)

if __name__=='__main__': unittest.main()
