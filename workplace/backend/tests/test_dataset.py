import json

import pytest

from scripts.seed_database import DatasetError, load_dataset


def test_loads_entire_source_catalog(dataset, dataset_dir):
    assert len(dataset.restaurants) == 120
    assert len(dataset.dishes) == 3_000
    assert {dish.restaurant_id for dish in dataset.dishes} == {
        r.id for r in dataset.restaurants
    }
    assert min(dish.spice_level for dish in dataset.dishes) == 0
    source = json.loads((dataset_dir / "restaurants.json").read_text(encoding="utf-8"))
    assert [r.model_dump() for r in dataset.restaurants] == source


@pytest.mark.parametrize(
    ("invalid_fields", "message"),
    [
        ({"id": "D0001"}, "duplicate identifier"),
        ({"restaurant_id": "R999"}, "unknown restaurant"),
        ({"price": 1.5}, "int_type"),
        ({"jain_friendly": True, "veg_type": "nonveg"}, "value_error"),
    ],
)
def test_rejects_invalid_records(tmp_path, dataset_dir, invalid_fields, message):
    restaurants = (dataset_dir / "restaurants.json").read_bytes()
    (tmp_path / "restaurants.json").write_bytes(restaurants)
    dishes = json.loads((dataset_dir / "dishes.json").read_text(encoding="utf-8"))
    dishes[1].update(invalid_fields)
    (tmp_path / "dishes.json").write_text(json.dumps(dishes), encoding="utf-8")

    with pytest.raises(DatasetError, match=message) as error:
        load_dataset(tmp_path)
    assert error.value.failed == 1


def test_rejects_incomplete_or_missing_files(tmp_path):
    with pytest.raises(DatasetError, match="could not read JSON"):
        load_dataset(tmp_path)
    (tmp_path / "restaurants.json").write_text("[]", encoding="utf-8")
    with pytest.raises(DatasetError, match="120 records"):
        load_dataset(tmp_path)
