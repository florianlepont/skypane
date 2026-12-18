# SPDX-License-Identifier: AGPL-3.0-only
"""An airport's English kind becomes its French word on a French page."""
import pytest

from companion import airport_names


@pytest.mark.parametrize("stored, french", (
    ("Paris-Orly Airport", "Aéroport de Paris-Orly"),
    ("Dzaoudzi Pamandzi International Airport", "Aéroport international de Dzaoudzi Pamandzi"),
    ("Agen La Garenne airport", "Aéroport d’Agen La Garenne"),
    ("Le Touquet-Côte d'Opale Airport", "Aéroport du Touquet-Côte d'Opale"),
    ("Amiens Glisy Airfield", "Aérodrome d’Amiens Glisy"),
    ("Nangis-Les Loges Aerodrome", "Aérodrome de Nangis-Les Loges"),
    ("Cazaux (BA 120) Air Base", "Base aérienne de Cazaux (BA 120)"),
    ("Aérodrome de Mimizan", "Aérodrome de Mimizan"),
    ("Airport", "Airport"),
))
def test_french_name(stored, french):
    assert airport_names.french_name(stored) == french
