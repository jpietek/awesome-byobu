"""Run inside an isolated Fedora CI desktop with a freshly staged HOME."""
import os
from collections import Counter
from pathlib import Path
import subprocess
import time

from Xlib import X, display

home = Path.home()
if home != Path('/tmp/terminal-setup-stage'):
    raise SystemExit('Run only in the CI stage')
os.environ.pop("TMUX", None)
os.environ.update(TMUX_TMPDIR=str(home / '.local/state/terminal-setup/tmux'))
desktop = display.Display()
root = desktop.screen().root


def wait_for(check, reason):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if result := check():
            return result
        time.sleep(0.2)
    if 'Terminal' in reason or 'colors' in reason:
        print(tmux('list-clients', '-F', '#{client_width}x#{client_height} #{client_termfeatures}'))
        print('First line', repr(tmux('capture-pane', '-ep').splitlines()[0][:180]))
        for y in [*range(0, 130, 5), *range(height - 70, height, 5)]:
            print(y, Counter(c[::-1].hex() for c in colors(y)).most_common(10))
    raise AssertionError(reason)


def prop(window, key):
    value = window.get_full_property(desktop.intern_atom(key), X.AnyPropertyType)
    return value.value if value else []


def full_window():
    for wid in prop(root, '_NET_CLIENT_LIST'):
        window = desktop.create_resource_object('window', wid)
        if desktop.intern_atom('_NET_WM_STATE_FULLSCREEN') in prop(window, '_NET_WM_STATE'):
            return window


def tmux(*args):
    return subprocess.check_output(['tmux', *args], text=True, timeout=5).strip()


def check_tab(name):
    wait_for(lambda: tmux('display-message', '-p', '#W') == name, 'Expected tmux tab ' + name)
    print('Tab', name, flush=True)


def colors(y):
    # The virtual display has 24-bit TrueColor pixels stored as B, G, R, X.
    width = desktop.screen().width_in_pixels
    data = win.get_image(0, y, width, 1, X.ZPixmap, 0xffffffff).data
    return [data[i:i + 3] for i in range(0, len(data), 4)]


def rgb(hexcolor):
    return bytes.fromhex(hexcolor)[::-1]


project = home / 'demo'
(project / '.git').mkdir(parents=True, exist_ok=True)
(project / '.git/HEAD').write_text('ref: refs/heads/topic\n')
(home / '.zshrc').write_text("PROMPT='ready> '\n")
wait_for(lambda: len(prop(root, '_NET_SUPPORTING_WM_CHECK')), 'Window manager did not start')
with subprocess.Popen([home / '.local/bin/terminal-stats', 'collect']) as collector:
    try:
        launcher = subprocess.Popen([home / '.local/bin/open-terminal-setup'], cwd=home)
        win = wait_for(full_window, 'Konsole did not enter fullscreen')
        geom = win.get_geometry()
        height = desktop.screen().height_in_pixels
        assert (geom.width, geom.height) == (desktop.screen().width_in_pixels, height)
        wait_for(lambda: subprocess.run(['tmux', 'has-session'], capture_output=True).returncode == 0,
                 'Konsole did not start the managed session')
        def attached():
            if launcher.poll() is not None:
                raise AssertionError('Konsole exited before attaching to tmux')
            return tmux('list-clients', '-F', '#{client_width}x#{client_height} #{client_termname}')
        print('Attached', wait_for(attached, 'No attached terminal client'))
        check_tab('~')
        tmux('send-keys', 'cd ~/demo', 'Enter')
        check_tab('demo:topic')
        tmux('send-keys', 'codex() { read -r answer; }', 'Enter', 'codex', 'Enter')
        check_tab('codex:demo:topic')
        assert tmux('display-message', '-p', '#{@jan_agent_label}') == 'codex:demo:topic'
        tmux('send-keys', 'Enter')
        check_tab('demo:topic')
        assert not tmux('display-message', '-p', '#{@jan_agent_label}')
        tmux('send-keys', 'claude() { read -r answer; }', 'Enter', 'claude', 'Enter')
        check_tab('claude:demo:topic')
        tmux('send-keys', 'Enter')
        check_tab('demo:topic')
        # A shell function tests the preexec hook without making a network connection.
        tmux('send-keys', 'ssh() { read -r answer; }', 'Enter', 'ssh -p 2222 me@fedora', 'Enter')
        check_tab('ssh:fedora')
        tmux('send-keys', 'Enter')
        check_tab('demo:topic')
        assert tmux('show-options', '-gv', 'status') == '2'
        # Draw on the terminal's very first row. A menubar, toolbar, tabs,
        # title bar or desktop panel would put this stripe below the top.
        tmux('send-keys', r"printf '\033[2J\033[H\033[48;2;29;78;216m%-80s|\033[0m\n' FEDORA", 'Enter')
        wait_for(lambda: rgb('1d4ed8') in colors(3), 'Terminal did not reach the top edge')
        def status_rows():
            palette = set().union(*(colors(y) for y in range(height - 70, height, 3)))
            return {rgb(c) for c in ('2563eb', '38bdf8', 'f472b6', '4ade80', '22d3ee', 'facc15')} <= palette
        wait_for(status_rows, 'Missing tab, CPU, load, network or clock colors')
        print('Fullscreen, top row, tab transitions and live status bar verified')
    finally:
        collector.terminate()
        subprocess.run(['tmux', 'kill-server'], capture_output=True)
