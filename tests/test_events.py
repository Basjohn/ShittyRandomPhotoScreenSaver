"""The run's own events: who subscribed hears them, in order, and nobody's fault or circle stops the others."""
from core.events import EventSystem


def test_a_subscriber_hears_its_own_events_until_it_goes():
    system, heard = EventSystem(), []
    mine = system.subscribe("setting", lambda event: heard.append(("mine", event.event_type, event.data)))
    system.subscribe("setting", lambda event: heard.append(("other", event.event_type, event.data)))
    system.publish("setting", 1)
    system.publish("something else", 2)
    assert heard == [("mine", "setting", 1), ("other", "setting", 1)]
    system.unsubscribe(mine)
    system.unsubscribe(mine)                                    # a second time is nothing
    system.publish("setting", 3)
    assert heard[2:] == [("other", "setting", 3)] and system.get_subscription_count() == 1
    system.clear()
    system.publish("setting", 4)
    assert len(heard) == 3 and system.get_subscription_count() == 0


def test_one_that_raises_or_goes_meanwhile_does_not_stop_the_rest(caplog):
    system, heard = EventSystem(), []

    def first(_event):
        system.unsubscribe(second)
        raise OSError("planted")

    system.subscribe("setting", first)
    second = system.subscribe("setting", lambda _event: heard.append("second"))
    system.subscribe("setting", lambda _event: heard.append("third"))
    system.publish("setting")
    assert heard == ["third"] and "planted" in caplog.text


def test_a_circle_of_events_ends():
    system, heard = EventSystem(), []
    system.subscribe("setting", lambda _event: (heard.append(1), system.publish("setting")))
    system.publish("setting")
    assert len(heard) == EventSystem.MAX_PUBLISH_DEPTH
    system.publish("setting")                                   # and the next one is heard again
    assert len(heard) == 2 * EventSystem.MAX_PUBLISH_DEPTH
