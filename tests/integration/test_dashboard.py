"""Every dashboard page, run for real on a full, a tiny, a one-channel and an empty database."""

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
pytest.importorskip("plotly")

from streamlit.testing.v1 import AppTest  # noqa: E402

from carrefour_receipts_api import config  # noqa: E402

DASHBOARD = Path(__file__).resolve().parents[2] / "src/carrefour_receipts_api/dashboard"
PAGES = sorted(path.name for path in (DASHBOARD / "views").glob("*.py"))


TITLES = {
    "overview.py": "Vue d'ensemble",
    "analysis.py": "Analyse financière",
    "prices.py": "Prix et inflation",
    "savings.py": "Fidélité et économies",
    "nutrition.py": "Nutrition",
    "quality.py": "Qualité des données",
    "assistant.py": "Assistant",
}


def _open(page: str, db: Path, monkeypatch, *, period: str | None = None, channel=None) -> AppTest:
    monkeypatch.setattr(config, "DUCKDB_PATH", str(db))
    app = AppTest.from_file(str(DASHBOARD / "Dashboard.py"), default_timeout=30).run()
    if period:
        app.sidebar.selectbox(key="period").set_value(period)
    if channel:
        app.sidebar.selectbox(key="channel").set_value(channel)
    app.switch_page(f"views/{page}").run()
    assert not app.exception, app.exception[0].message
    return app


def _text(app: AppTest) -> str:
    return "\n".join(str(e.value) for kind in (app.markdown, app.caption, app.info) for e in kind)


def _tiles(app: AppTest) -> dict[str, str]:
    return {metric.label: metric.value for metric in app.metric}


@pytest.mark.parametrize("page", PAGES)
@pytest.mark.parametrize("period", [None, "Toute la période", "2024"])
def test_page_renders_on_three_years(page, period, demo_db, monkeypatch):
    app = _open(page, demo_db, monkeypatch, period=period)
    assert app.title[0].value == TITLES[page]
    assert "nan" not in _text(app).lower().split()


@pytest.mark.parametrize("page", PAGES)
def test_page_renders_for_one_channel(page, demo_db, monkeypatch):
    _open(page, demo_db, monkeypatch, period="Toute la période", channel="drive")


@pytest.mark.parametrize("page", PAGES)
def test_page_renders_with_a_few_receipts(page, fixtures_db, monkeypatch):
    _open(page, fixtures_db, monkeypatch)


def test_missing_database_says_what_to_do(tmp_path, monkeypatch):
    app = _open("overview.py", tmp_path / "none.duckdb", monkeypatch)
    assert "make build" in app.warning[0].value


def test_unknown_loyalty_is_said_not_counted_as_zero(demo_db, monkeypatch):
    app = _open("savings.py", demo_db, monkeypatch, period="2024")
    # The generator hides the cagnotte earned from March to May 2024.
    assert "**Inconnu** : mars 2024 à mai 2024." in _text(app)
    earned = next(metric for metric in app.metric if metric.label == "Cagnotte gagnée")
    assert earned.delta == "9 mois sur 12"


def test_voucher_discount_counts_as_a_saving(demo_db, monkeypatch):
    shown = _tiles(_open("savings.py", demo_db, monkeypatch, period="Toute la période"))
    assert shown["Bons d'achat"].endswith("€") and shown["Bons d'achat"][0] != "0"


def test_known_inflation_reaches_the_page(demo_db, monkeypatch):
    app = _open("prices.py", demo_db, monkeypatch)
    shown = _tiles(app)["Votre inflation alimentaire"]
    assert shown.startswith("+") and 3.5 <= float(shown[1:].split(" ")[0].replace(",", ".")) <= 4.5


def test_change_is_measured_against_a_period_of_the_same_length(demo_db, monkeypatch):
    app = _open("overview.py", demo_db, monkeypatch)
    assert "Évolutions par rapport à : décembre 2023 à novembre 2024." in _text(app)
    everything = _open("overview.py", demo_db, monkeypatch, period="Toute la période")
    assert "Évolutions" not in _text(everything)  # nothing before to compare with


def test_nutrition_does_not_depend_on_the_household_by_default(demo_db, monkeypatch):
    app = _open("nutrition.py", demo_db, monkeypatch)
    assert not app.warning
    assert "pas ce que chacun a mangé" in _text(app)
    # Two people cannot live on what the fictional receipts bring home: the page says so.
    app.radio(key="basis").set_value("Par personne du foyer et par jour").run()
    assert not app.exception
    assert "`HOUSEHOLD_SIZE=2`" in app.warning[0].value


def test_every_benchmark_can_be_followed_over_time(demo_db, monkeypatch):
    app = _open("nutrition.py", demo_db, monkeypatch, period="Toute la période")
    assert len(app.selectbox(key="benchmark").options) == 23
    for key in (("daily_dozen", "flaxseed"), ("pnns", "alcohol"), ("eu_reference", "sugars")):
        app.selectbox(key="benchmark").set_value(key).run()
        assert not app.exception, key
