"""The easing curves the transitions run on."""


def test_easing_curves():
    """Test different easing curves."""
    from core.animation.easing import (
        linear, quad_in, quad_out, sine_in, sine_out,
        elastic_out, bounce_out, back_out
    )
    
    # Test linear
    assert linear(0.0) == 0.0
    assert linear(0.5) == 0.5
    assert linear(1.0) == 1.0
    
    # Test quad_in (accelerating)
    assert quad_in(0.0) == 0.0
    assert quad_in(0.5) < 0.5  # Slower at start
    assert quad_in(1.0) == 1.0
    
    # Test quad_out (decelerating)
    assert quad_out(0.0) == 0.0
    assert quad_out(0.5) > 0.5  # Faster at start
    assert quad_out(1.0) == 1.0
    
    # Test sine curves
    assert 0.0 <= sine_in(0.5) <= 1.0
    assert 0.0 <= sine_out(0.5) <= 1.0
    
    # Test special curves (elastic, bounce, back)
    # These can overshoot but should end at 1.0
    assert abs(elastic_out(1.0) - 1.0) < 0.01
    assert abs(bounce_out(1.0) - 1.0) < 0.01
    assert abs(back_out(1.0) - 1.0) < 0.01
