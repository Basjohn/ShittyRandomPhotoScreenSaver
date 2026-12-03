"""Exercise Linux media services against private synthetic fixtures only."""
from __future__ import annotations
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def isolated_environment(out):
    home = out / 'home'
    config = out / 'config'
    runtime = out / 'runtime'
    for directory in (home, config, runtime):
        directory.mkdir(mode=0o700)
    env = os.environ.copy()
    env.update(HOME=str(home), XDG_CONFIG_HOME=str(config), XDG_RUNTIME_DIR=str(runtime))
    for key in ('DBUS_SESSION_BUS_ADDRESS', 'PULSE_SERVER', 'PULSE_COOKIE', 'PULSE_CLIENTCONFIG'):
        env.pop(key, None)
    return env

def mpris_proof(out):
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    socket_path = out / 'bus'
    if socket_path.exists():
        raise RuntimeError(f'private bus path already exists: {socket_path}')
    address = f'unix:path={socket_path}'
    child_env = isolated_environment(out)
    report = {'passed': False, 'scope': 'private simulated MPRIS player; no real desktop or audio proof'}
    daemon = None
    service = None
    thread = None
    bus = None
    original_open = None
    original_recv = None
    listener = None
    listener_stop = threading.Event()
    listener_errors = []
    stop = threading.Event()
    errors = []
    received = []
    try:
        from jeepney import DBusAddress, HeaderFields, MessageType, message_bus, new_method_call, new_method_return, new_signal
        from jeepney.io import blocking
        from core.media.mpris_controller import LinuxMprisMediaController, JeepneySessionBus, MPRIS_PATH, PLAYER_INTERFACE

        daemon = subprocess.Popen(['dbus-daemon', '--session', '--nofork', f'--address={address}'],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, env=child_env)
        deadline = time.monotonic() + 5
        while not socket_path.exists():
            if daemon.poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError('private dbus-daemon did not start')
            time.sleep(.02)
        original_open = blocking.open_dbus_connection
        service = original_open(bus=address)
        reply = service.send_and_get_reply(new_method_call(message_bus, 'RequestName', 'su',
                                           ('org.mpris.MediaPlayer2.spotify', 0)), timeout=2)
        if reply.body[0] != 1:
            raise RuntimeError(f'could not own test player name: {reply.body!r}')
        properties = {
            'Metadata': ('a{sv}', {'xesam:title': ('s', 'Fixture title'),
                                    'xesam:artist': ('as', ['Fixture artist']),
                                    'mpris:length': ('x', 120000000),
                                    'mpris:trackid': ('o', '/fixture/track')}),
            'PlaybackStatus': ('s', 'Playing'), 'Position': ('x', 12000000),
            'Volume': ('d', .5), 'CanPlay': ('b', True), 'CanPause': ('b', True),
            'CanSeek': ('b', True), 'CanGoNext': ('b', True), 'CanGoPrevious': ('b', True),
        }

        def serve():
            try:
                while not stop.is_set():
                    try:
                        message = service.receive(timeout=.2)
                    except TimeoutError:
                        continue
                    if message.header.message_type != MessageType.method_call:
                        continue
                    member = message.header.fields.get(HeaderFields.member)
                    received.append((member, list(message.body)))
                    if member == 'GetAll' and message.body == (PLAYER_INTERFACE,):
                        answer = new_method_return(message, 'a{sv}', (properties,))
                    elif member in ('PlayPause', 'SetPosition'):
                        answer = new_method_return(message)
                    else:
                        raise RuntimeError(f'unexpected fixture call: {member} {message.body!r}')
                    service.send(answer)
            except Exception as exc:
                if not stop.is_set():
                    errors.append(repr(exc))

        thread = threading.Thread(target=serve, name='private-mpris-fixture', daemon=True)
        thread.start()
        blocking.open_dbus_connection = lambda bus='SESSION', **kw: original_open(bus=address, **kw)
        bus = JeepneySessionBus()
        controller = LinuxMprisMediaController(app_filter='spotify', bus=bus)
        results = []
        controller.set_command_result_handler(results.append)
        controller.set_work_executor(lambda work: (work(), True)[1])
        provider, info = controller.get_current_track_from_io_worker()
        if provider != 'spotify' or info is None or (info.title, info.artist, info.position_ms, info.duration_ms) != ('Fixture title', 'Fixture artist', 12000, 120000):
            raise AssertionError(f'production query mismatch: {provider!r}, {info!r}')
        if not controller.play_pause() or not controller.seek_fraction(.5):
            raise AssertionError('controller did not submit both commands')
        if len(results) != 2 or not all(item.succeeded for item in results):
            raise AssertionError(f'command results failed: {results!r}')
        if ('PlayPause', []) not in received or ('SetPosition', ['/fixture/track', 60000000]) not in received:
            raise AssertionError(f'fixture did not receive expected commands: {received!r}')
        if errors:
            raise RuntimeError(f'fixture service failed: {errors!r}')
        ready = threading.Event()
        changed = threading.Event()
        reasons = []
        connection_class = type(service)
        original_recv = connection_class.recv_messages

        def observed_recv(connection, **kwargs):
            if connection is bus._listen_connection:
                ready.set()
            return original_recv(connection, **kwargs)

        connection_class.recv_messages = observed_recv

        def listen():
            try:
                bus.listen_for_changes(lambda reason: (reasons.append(reason), changed.set()), listener_stop)
            except Exception as exc:
                listener_errors.append(repr(exc))

        listener = threading.Thread(target=listen, name='private-mpris-listener', daemon=True)
        listener.start()
        if not ready.wait(2):
            raise RuntimeError(f'listener did not reach receive: {listener_errors!r}')
        service.send(new_signal(DBusAddress(MPRIS_PATH, interface='org.freedesktop.DBus.Properties'),
                                'PropertiesChanged', 'sa{sv}as',
                                (PLAYER_INTERFACE, {'PlaybackStatus': ('s', 'Paused')}, [])))
        if not changed.wait(2) or 'mpris_properties' not in reasons:
            raise RuntimeError(f'listener did not receive property change: {reasons!r}')
        listener_stop.set()
        bus.interrupt_listen()
        listener.join(timeout=2)
        if listener.is_alive() or listener_errors:
            raise RuntimeError(f'listener did not retire cleanly: {listener_errors!r}')
        report.update(passed=True, provider=provider, title=info.title, artist=info.artist,
                      position_ms=info.position_ms, duration_ms=info.duration_ms, calls=received,
                      signal_reasons=reasons, listener_retired=True)
    except Exception as exc:
        report['error'] = repr(exc)
    finally:
        stop.set()
        listener_stop.set()
        if bus is not None:
            bus.interrupt_listen()
        if listener is not None:
            listener.join(timeout=2)
            if listener.is_alive():
                report.update(passed=False, cleanup_error='listener thread did not stop')
        if original_recv is not None:
            connection_class.recv_messages = original_recv
        if original_open is not None:
            blocking.open_dbus_connection = original_open
        if bus is not None and bus._connection is not None:
            bus._connection.close()
        if thread is not None:
            thread.join(timeout=3)
            if thread.is_alive():
                report.update(passed=False, cleanup_error='fixture thread did not stop')
        if service is not None:
            service.close()
        if daemon is not None:
            if daemon.poll() is None:
                daemon.terminate()
            try:
                _, stderr = daemon.communicate(timeout=3)
            except subprocess.TimeoutExpired:
                daemon.kill()
                _, stderr = daemon.communicate(timeout=3)
                report.update(passed=False, cleanup_error='private daemon required kill')
            report['daemon_stderr'] = stderr
            report['daemon_returncode'] = daemon.returncode
            if daemon.returncode not in (0, -15):
                report.update(passed=False, cleanup_error='private bus exited unexpectedly')
        if errors:
            report.update(passed=False, service_errors=errors)
        (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))
    return 0 if report['passed'] else 1


def pulse_proof(out, pulse_root):
    root = pulse_root.resolve(strict=True) if pulse_root is not None else None
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    private = out / 'private'
    private.mkdir(mode=0o700)
    home = private / 'home'
    config_home = private / 'config'
    runtime = private / 'runtime'
    for directory in (home, config_home, runtime):
        directory.mkdir(mode=0o700)
    child_env = os.environ.copy()
    child_env.update(HOME=str(home), XDG_CONFIG_HOME=str(config_home), XDG_RUNTIME_DIR=str(runtime))
    for key in ('PULSE_SERVER', 'PULSE_COOKIE', 'PULSE_CLIENTCONFIG'):
        child_env.pop(key, None)
    socket = private / 'pulse.socket'
    if socket.exists():
        raise RuntimeError('private socket already exists')
    pactl = shutil.which('pactl')
    pacat = shutil.which('pacat')
    if not pactl or not pacat:
        raise RuntimeError('pactl and pacat are required')
    if root is None:
        daemon_path = shutil.which('pulseaudio')
        if not daemon_path:
            raise RuntimeError('installed pulseaudio is required without --pulse-root')
        daemon_command = [daemon_path]
        module_option = []
    else:
        candidates = list((root / 'usr/lib').glob('**/pulse-*/modules/module-null-sink.so'))
        if len(candidates) != 1:
            raise RuntimeError(f'expected one extracted null-sink module, found {candidates}')
        modules = candidates[0].parent
        daemon_path = root / 'usr/bin/pulseaudio'
        lib = root / 'usr/lib/x86_64-linux-gnu'
        if not daemon_path.is_file():
            raise RuntimeError('extracted pulseaudio is missing')
        daemon_command = ['/lib64/ld-linux-x86-64.so.2', '--library-path',
                          f'{lib / "pulseaudio"}:{lib}:{modules}', str(daemon_path)]
        module_option = [f'--dl-search-path={modules}']
    server = f'unix:{socket}'
    config = private / 'daemon.pa'
    config.write_text(f'load-module module-native-protocol-unix socket={socket} auth-anonymous=1\n'
                      'load-module module-null-sink sink_name=srpss_private\n'
                      'set-default-sink srpss_private\n', encoding='utf-8')
    report = {'passed': False, 'scope': 'private null sink and silent synthetic Spotify stream; not a real client or desktop server'}
    daemon = stream = None
    old_pactl = None
    old_available = None
    daemon_log = (out / 'daemon.log').open('w', encoding='utf-8')
    stream_log = (out / 'stream.log').open('w', encoding='utf-8')

    def command(*cmd, timeout=3):
        result = subprocess.run([pactl, f'--server={server}', *cmd], capture_output=True, text=True,
                                timeout=timeout, env=child_env)
        if result.returncode:
            raise RuntimeError(f'pactl {cmd!r} failed: {result.stderr.strip()}')
        return result.stdout

    try:
        from core.media import pulse_volume
        daemon = subprocess.Popen([*daemon_command, '--daemonize=no', '--use-pid-file=no', '-n', f'--file={config}',
                                   *module_option, '--exit-idle-time=-1', '--disable-shm=yes'],
                                  stdout=daemon_log, stderr=subprocess.STDOUT, env=child_env)
        deadline = time.monotonic() + 8
        while True:
            if daemon.poll() is not None:
                raise RuntimeError('private daemon exited before readiness; see daemon.log')
            try:
                sink = command('get-default-sink', timeout=1).strip()
                if sink == 'srpss_private':
                    break
            except (RuntimeError, subprocess.TimeoutExpired):
                pass
            if time.monotonic() >= deadline:
                raise RuntimeError('private daemon readiness timed out; see daemon.log')
            time.sleep(.05)
        with open('/dev/zero', 'rb') as silence:
            stream = subprocess.Popen([pacat, f'--server={server}', '--playback', '--device=srpss_private',
                                       '--raw', '--format=s16le', '--rate=48000', '--channels=2',
                                       '--property=application.process.binary=spotify'],
                                      stdin=silence, stdout=subprocess.DEVNULL, stderr=stream_log, env=child_env)
        old_pactl, old_available = pulse_volume.pactl, pulse_volume.pactl_available
        pulse_volume.pactl = lambda *a, timeout=3: command(*a, timeout=timeout)
        pulse_volume.pactl_available = lambda: True
        controller = pulse_volume.PulseAppVolumeController('spotify')
        deadline = time.monotonic() + 5
        while controller.get_volume() is None:
            if stream.poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError('synthetic Spotify sink input not found; see stream.log')
            time.sleep(.05)
        before = controller.get_volume()
        if not controller.set_volume(.25):
            raise AssertionError('production app-volume setter failed')
        after = controller.get_volume()
        if after is None or abs(after - .25) > .01:
            raise AssertionError(f'production app-volume result: {after!r}')
        state = pulse_volume._default_sink_state()
        if state is None or state[0] != 'srpss_private':
            raise AssertionError(f'production default sink state: {state!r}')
        command('set-sink-mute', 'srpss_private', '1')
        muted = pulse_volume._default_sink_state()
        if muted is None or not muted[2]:
            raise AssertionError(f'production default sink mute state: {muted!r}')
        sources = command('list', 'short', 'sources')
        if 'srpss_private.monitor' not in sources:
            raise AssertionError('private null-sink monitor missing')
        report.update(passed=True, default_sink=state[0], system_muted=muted[2],
                      app_volume_before=before, app_volume_after=after, monitor='srpss_private.monitor')
    except Exception as exc:
        report['error'] = repr(exc)
    finally:
        if old_pactl is not None:
            pulse_volume.pactl, pulse_volume.pactl_available = old_pactl, old_available
        for name, child in (('stream', stream), ('daemon', daemon)):
            if child is not None:
                if child.poll() is None:
                    child.terminate()
                try:
                    child.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=3)
                    report.update(passed=False, cleanup_error=f'{name} required kill')
                report[f'{name}_returncode'] = child.returncode
                if child.returncode not in (0, -15):
                    report.update(passed=False, cleanup_error=f'{name} exited unexpectedly')
        daemon_log.close()
        stream_log.close()
        (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))
    return 0 if report['passed'] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', required=True, choices=('mpris', 'pulse'))
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--pulse-root', type=Path)
    args = parser.parse_args()
    if args.mode != 'pulse' and args.pulse_root is not None:
        parser.error('--pulse-root requires --mode pulse')
    if sys.platform != 'linux':
        parser.error('Linux only')
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        parser.error('output directory must be empty')
    with tempfile.TemporaryDirectory(prefix='srpss-service-', dir='/tmp') as path:
        workspace = Path(path)
        try:
            status = mpris_proof(workspace) if args.mode == 'mpris' else pulse_proof(workspace, args.pulse_root)
        except Exception as exc:
            status = 1
            (workspace / 'report.json').write_text(json.dumps({'passed': False, 'error': repr(exc)}, indent=2) + '\n', encoding='utf-8')
            print(f'[MEDIA-PROOF] Failed: {exc}; receipt: {output / "report.json"}', file=sys.stderr)
        for name in ('report.json', 'daemon.log', 'stream.log'):
            source = workspace / name
            if source.is_file():
                shutil.copy2(source, output / name)
        return status


if __name__ == '__main__':
    sys.exit(main())
