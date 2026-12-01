"""Tests for the Draft and Explore pages and the hero search keys."""

import pytest

from doracle.app import app
from doracle.heroes import find_hero, search_keys


@pytest.fixture()
def client():
    with app.test_client() as client:
        yield client


def test_search_keys_include_the_names_players_use():
    assert "windranger" in search_keys(find_hero("Windrunner")).split()
    assert "clockwerk" in search_keys(find_hero("Rattletrap")).split()
    assert "antimage" in search_keys(find_hero("Antimage")).split()


@pytest.mark.parametrize("path", ["/", "/explore"])
def test_pages_have_the_search_bar(client, path):
    html = client.get(path).get_data(as_text=True)

    assert 'id="heroSearch"' in html
    assert 'data-search="windrunner windrunner windranger"' in html


def test_heroes_are_sorted_by_name(client):
    html = client.get("/").get_data(as_text=True)

    assert html.index('title="Abaddon"') < html.index('title="Lina"') < html.index('title="Zeus"')


def test_pages_load_nothing_from_the_internet(client):
    html = client.get("/").get_data(as_text=True)

    assert "https://" not in html
