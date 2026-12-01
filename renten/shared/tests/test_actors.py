import pytest

from renten.shared.actors import ActorKind, ActorRef


def test_system_actor_names_the_job() -> None:
    actor = ActorRef.system("expire_hold")

    assert actor == ActorRef(ActorKind.SYSTEM, "expire_hold", "expire_hold")


def test_actor_needs_an_id() -> None:
    with pytest.raises(ValueError):
        ActorRef(ActorKind.USER, "", "Rahim")
