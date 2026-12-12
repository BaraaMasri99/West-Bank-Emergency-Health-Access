from pathlib import Path
import json, hashlib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, RobustScaler
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.model_selection import train_test_split
from jsonschema import Draft202012Validator

SEED = 42
TARGET = 'health_access_difficulty'
ID = 'synthetic_household_id'
RAW_FEATURES = ['locality_type', 'physician_clinic_available', 'health_center_available', 'hospital_available', 'pharmacy_available', 'mobile_clinic_available', 'closest_health_facility_distance_km', 'transport_mode', 'estimated_travel_time_minutes', 'closure_exposure', 'household_size', 'elderly_members', 'disabled_members', 'health_insurance', 'income_band']
FACILITY_COLUMNS = ['physician_clinic_available', 'health_center_available', 'hospital_available', 'pharmacy_available', 'mobile_clinic_available']
FEATURES = RAW_FEATURES + ['available_facility_types']
NOMINAL = ['locality_type', 'transport_mode']
ORDINAL = ['income_band']
NUMERICAL = ['closest_health_facility_distance_km', 'estimated_travel_time_minutes', 'household_size', 'elderly_members', 'disabled_members'] + ['available_facility_types']
BINARY = ['physician_clinic_available', 'health_center_available', 'hospital_available', 'pharmacy_available', 'mobile_clinic_available', 'closure_exposure', 'health_insurance']
SCHEMA = json.loads(Path(__file__).with_name('prediction_input.schema.json').read_text())

def validate_input(record):
    Draft202012Validator(SCHEMA).validate(record)
    for k in NUMERICAL[:-1]:
        if not np.isfinite(record[k]):
            raise ValueError(f'Non-finite value: {k}')
    for k in ['elderly_members', 'disabled_members']:
        if record[k] > record['household_size']:
            raise ValueError(f'{k} exceeds household_size')
    return record

def prediction_frame(record):
    validate_input(record)
    frame = pd.DataFrame([record], columns=RAW_FEATURES)
    frame['available_facility_types'] = frame[FACILITY_COLUMNS].sum(axis=1)
    return frame[FEATURES]

def load_clean(path):
    raw = pd.read_csv(path, dtype={ID: str})
    required = set(RAW_FEATURES + [ID, TARGET, 'is_synthetic', 'source_basis', 'generation_seed'])
    if not required <= set(raw.columns):
        raise ValueError(f'Missing columns: {required-set(raw.columns)}')
    if raw[ID].isna().any() or raw[ID].duplicated().any():
        raise ValueError('Missing or duplicated household IDs; review source')
    if not raw[TARGET].isin([0,1]).all():
        raise ValueError('Invalid target')
    if not raw['is_synthetic'].astype(str).str.lower().eq('true').all():
        raise ValueError('Expected synthetic records only')
    if not raw['generation_seed'].eq(SEED).all() or raw['source_basis'].isna().any() or raw['source_basis'].nunique() != 1:
        raise ValueError('Unexpected provenance or generation seed; review source')
    invalid = (raw.elderly_members > raw.household_size) | (raw.disabled_members > raw.household_size)
    clean = raw.loc[~invalid].copy()
    # Fail on unexpected changes instead of silently changing the frozen dataset.
    for k in RAW_FEATURES:
        if clean[k].isna().any():
            raise ValueError(f'Unexpected missing values in frozen dataset: {k}; review before refreezing')
    for record in clean[RAW_FEATURES].to_dict('records'):
        validate_input(record)
    clean['available_facility_types'] = clean[FACILITY_COLUMNS].sum(axis=1)
    return raw, clean, raw.loc[invalid].copy()

def make_preprocessor():
    return ColumnTransformer([
        ('nominal', Pipeline([('impute', SimpleImputer(strategy='most_frequent')), ('encode', OneHotEncoder(handle_unknown='ignore'))]), NOMINAL),
        ('ordinal', Pipeline([('impute', SimpleImputer(strategy='most_frequent')), ('encode', OrdinalEncoder(categories=[['low','middle','high']], handle_unknown='use_encoded_value', unknown_value=-1))]), ORDINAL),
        ('numerical', Pipeline([('impute', SimpleImputer(strategy='median')), ('scale', RobustScaler())]), NUMERICAL),
        ('binary', SimpleImputer(strategy='most_frequent'), BINARY)
    ], remainder='drop')

def freeze_split(clean):
    # Preserve original CSV order for a reproducible 70/30 split.
    train, test = train_test_split(clean, test_size=.30, stratify=clean[TARGET], random_state=SEED)
    manifest = pd.concat([part[[ID]].assign(split=name) for name,part in [('train',train),('test',test)]],ignore_index=True)
    assert len(manifest)==len(clean) and manifest[ID].is_unique
    return train, test, manifest

def sha256(path):
    payload = Path(path).read_bytes()
    # The frozen CSV checksums use LF regardless of Git's checkout settings.
    if Path(path).suffix.lower() == ".csv":
        payload = payload.replace(b"\r\n", b"\n")
    return hashlib.sha256(payload).hexdigest()

# Shared project entry points. All paths are relative to the module or explicit.
CSV_NAME = 'Virtual_PCBS_Compatible_Health_Access_Classification_Dataset.csv'
FOUNDATIONS_DIR = Path(__file__).resolve().parent
EXPECTED_COUNTS = {'raw': 3278, 'clean': 3262, 'excluded': 16,
                   'train': 2283, 'test': 979}


def resolve_data_path(path=None):
    """Find the original CSV without selecting a different dataset by accident."""
    if path is not None:
        candidate = Path(path).expanduser().resolve()
        if not candidate.is_file():
            raise FileNotFoundError(candidate)
        return candidate
    roots = (FOUNDATIONS_DIR, *FOUNDATIONS_DIR.parents)
    for root in roots:
        for sub in ('data/synthetic', 'synthetic', ''):
            candidate = root / sub / CSV_NAME
            if candidate.is_file():
                return candidate
    raise FileNotFoundError(f'Original CSV not found: {CSV_NAME}. Set DATA_PATH explicitly.')


def quality_report(raw, clean, rejected):
    return {
        'raw_rows': len(raw), 'clean_rows': len(clean), 'rejected_rows': len(rejected),
        'raw_columns': raw.shape[1], 'raw_missing_cells': int(raw.isna().sum().sum()),
        'clean_missing_cells': int(clean.isna().sum().sum()),
        'duplicate_raw_rows': int(raw.duplicated().sum()),
        'duplicate_ids': int(raw[ID].duplicated().sum()),
        'duplicate_clean_rows': int(clean.duplicated().sum()),
        'duplicate_predictor_rows': int(clean[FEATURES].duplicated().sum()),
        'invalid_elderly': int((raw.elderly_members > raw.household_size).sum()),
        'invalid_disabled': int((raw.disabled_members > raw.household_size).sum()),
        'constant_columns': raw.columns[raw.nunique(dropna=False) == 1].tolist(),
    }


def check_expected_snapshot(raw, clean, rejected):
    observed = (len(raw), len(clean), len(rejected))
    expected = tuple(EXPECTED_COUNTS[k] for k in ('raw','clean','excluded'))
    if observed != expected:
        raise ValueError(f'Dataset snapshot changed: {observed} != {expected}. Review before freezing.')


def feature_target(frame):
    return frame.loc[:, FEATURES].copy(), frame[TARGET].copy()


def load_frozen_splits(data_path, output_dir=None):
    """Reopen a frozen handoff by ID, preserving the exported within-split order."""
    output_dir = Path(output_dir or FOUNDATIONS_DIR / 'outputs')
    metadata = json.loads((output_dir / 'handoff_metadata.json').read_text())
    manifest_path = output_dir / 'split_manifest.csv'
    if sha256(data_path) != metadata['source_sha256']:
        raise ValueError('Source CSV checksum differs from the frozen snapshot.')
    if sha256(manifest_path) != metadata['manifest_sha256']:
        raise ValueError('Split manifest checksum differs from the frozen snapshot.')
    if metadata['features'] != FEATURES or metadata['target'] != TARGET or metadata['seed'] != SEED:
        raise ValueError('Feature/split contract mismatch.')
    raw, clean, rejected = load_clean(data_path)
    check_expected_snapshot(raw, clean, rejected)
    manifest = pd.read_csv(manifest_path, dtype={ID: str})
    indexed = clean.set_index(ID, drop=False)
    if not manifest[ID].is_unique or set(manifest[ID]) != set(indexed.index):
        raise ValueError('Manifest must cover every cleaned ID exactly once.')
    if set(manifest['split']) != {'train','test'}:
        raise ValueError('Unknown or missing split.')
    parts = tuple(indexed.loc[manifest.loc[manifest['split'].eq(name), ID]].reset_index(drop=True)
                  for name in ('train','test'))
    if tuple(map(len, parts)) != tuple(EXPECTED_COUNTS[k] for k in ('train','test')):
        raise ValueError('Unexpected split sizes.')
    return parts
