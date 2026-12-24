"""How a test gives up an engine it built itself: the product's own stop, without the event loop it would wait for."""


def end_engine(engine) -> None:
    """The exiting stop; then at once what it leaves to the event loop, which no test runs: its wait for the windows is
    called off (its end would quit the next test's loop) and the kernel's threads and services end."""
    engine.stop()
    barrier = getattr(engine, "_pending_runtime_destruction_barrier", None)
    if barrier is not None:
        barrier.cancel_for_terminal_shutdown()
    engine.kernel.end(reason="test")
