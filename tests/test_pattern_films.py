"""The pattern films' tool against the engine the page runs."""
from browser import Engine
from tools.pattern_films import listing
from wire import remote_state

def test_films_list_every_pattern_the_engine_has():
    assert [card["name"] for card in listing()] == remote_state(Engine().blender)["patterns"]
