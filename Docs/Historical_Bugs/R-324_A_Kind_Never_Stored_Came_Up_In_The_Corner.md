# R-324: A kind never stored came up in the corner

**Seen:** found by an audit on 1 Jan. Custom, with a stored place for the framed modes and none for Sphere, started in
a framed mode: the change to Sphere drew its card at (0, 0), in the corner of the display. A start in Sphere put it on
its authored place, (30, 30) for the top left.

**Cause:** the place refused the authored origin while a rectangle was stored, and nobody gave it again when the change
of mode left that rectangle. The origin was still the (0, 0) it was made with.

**Cure:** `VisualizerPlace.set_authored_outer_origin` keeps the origin always and draws it only where nothing is stored.
It is planned for a card of the authored size (`resolved_outer_size`), not for the stored one: a card at the centre or
at the right would otherwise stand off by half or all of the difference.

**Guard:** `test_a_change_to_a_kind_never_stored_puts_the_card_where_a_start_in_it_does`
(`tests/test_visualizer_custom_geometry_profiles.py`), with the real display manager, at the top left, the centre and
the bottom right. Either half of the cure taken back fails it.

**Left:** after a hop to another display, and at a start once Media is stored, the place is another one
([plan](../Tasks/DeadCode.md#never-placed)).
