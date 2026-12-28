"""Float32 camera-stage boundaries are stable without erasing authored fractional coverage."""
import math
import struct
from types import SimpleNamespace
import pytest

from rendering.quick.scene3d.frame import item_pixel_rect


def f32(value):
    return struct.unpack('f',struct.pack('f',value))[0]


def frame(width,height,dpr,*,x=16.,y=16.,viewport_origin=(0,0)):
    window_width,window_height=width+32,height+32
    # Exact intended affine stage mapped through the same binary32 coefficients
    # Qt supplies to the production node, including translation cancellation.
    matrix=(2/window_width,0,0,0,0,2/window_height,0,0,0,0,1,0,
            -1+2*x/window_width,-1+2*y/window_height,0,1)
    return SimpleNamespace(logical_size=(width,height),matrix_values=tuple(map(f32,matrix)),
        viewport=(*viewport_origin,round(window_width*dpr),round(window_height*dpr)))


@pytest.mark.parametrize('size',((630.,420.),(1260.,420.),(630.,840.)))
@pytest.mark.parametrize('dpr',(1.,1.5,2.))
def test_integer_stage_and_dpr_bounds_survive_qt_float32_matrix(size,dpr):
    width,height=size
    assert item_pixel_rect(frame(width,height,dpr))==(round(16*dpr),round(16*dpr),round(width*dpr),round(height*dpr))


@pytest.mark.parametrize('dpr',(1.,1.5,2.))
def test_actual_fractional_coverage_is_still_outward_and_viewport_origin_preserved(dpr):
    width,height=630.125,420.75;x,y=16.25,16.5;origin=(17,23)
    f=frame(width,height,dpr,x=x,y=y,viewport_origin=origin)
    # Physical scaling uses the actual integer render viewport, as in production.
    sx=f.viewport[2]/(width+32);sy=f.viewport[3]/(height+32)
    left=math.floor(origin[0]+x*sx);right=math.ceil(origin[0]+(x+width)*sx)
    bottom=math.floor(origin[1]+y*sy);top=math.ceil(origin[1]+(y+height)*sy)
    assert item_pixel_rect(f)==(left,bottom,right-left,top-bottom)


def test_subpixel_edge_outside_transform_uncertainty_is_not_snapped():
    assert item_pixel_rect(frame(630.,420.,1.,x=16.001,y=16.001))==(16,16,631,421)


def test_negative_fractional_edge_keeps_viewport_clipping():
    f=frame(630.,420.,1.,x=-.25,y=-.5)
    assert item_pixel_rect(f)==(0,0,630,420)


# ------------------------------------------------------------------------------------------- cost at rest
def test_an_unchanged_frame_is_not_resolved_again(monkeypatch):
    """Renderers ask every frame; equal inputs (fresh frame objects, as production builds them) return the
    remembered rect without the uncertainty arithmetic, and a changed matrix is resolved (negative control)."""
    from rendering.quick.scene3d import frame as owner
    calls = []
    real = owner._item_pixel_rect

    def counted(*args):
        calls.append(args)
        return real(*args)
    monkeypatch.setattr(owner, "_item_pixel_rect", counted)
    monkeypatch.setattr(owner, "_RECT_MEMO", {})
    first = item_pixel_rect(frame(630., 420., 1.5))
    assert len(calls) == 1
    assert item_pixel_rect(frame(630., 420., 1.5)) == first
    assert item_pixel_rect(frame(630., 420., 1.5)) == first
    assert len(calls) == 1                                  # at rest: no resolve
    assert item_pixel_rect(frame(630., 420., 1.5, x=20.)) != first
    assert len(calls) == 2                                  # a change is seen


def test_remembered_rects_are_bounded_and_unhashable_frames_still_resolve(monkeypatch):
    from rendering.quick.scene3d import frame as owner
    monkeypatch.setattr(owner, "_RECT_MEMO", {})
    for step in range(3 * owner._RECT_MEMO_LIMIT):          # an item being resized every frame
        item_pixel_rect(frame(630. + step, 420., 1.))
        assert len(owner._RECT_MEMO) <= owner._RECT_MEMO_LIMIT
    listed = frame(630., 420., 1.)
    listed.matrix_values = list(listed.matrix_values)
    assert item_pixel_rect(listed) == item_pixel_rect(frame(630., 420., 1.))


def test_a_cards_rect_counts_its_rows_from_the_bottom_and_ends_at_the_windows_edge():
    from types import SimpleNamespace

    from rendering.quick.scene3d.frame import item_pixel_rect as rect

    width, height = 256, 144

    def card(left, top, w, h):
        return SimpleNamespace(viewport=(0, 0, width, height), logical_size=(w, h), matrix_values=(
            2 / width, 0, 0, 0, 0, -2 / height, 0, 0, 0, 0, 1, 0, 2 * left / width - 1, 1 - 2 * top / height, 0, 1))
    assert rect(card(0, 0, width, height)) == (0, 0, width, height)
    assert rect(card(40, 20, 120, 80)) == (40, height - 20 - 80, 120, 80)
    assert rect(card(200, -10, 120, 80)) == (200, height - 70, width - 200, 70)
