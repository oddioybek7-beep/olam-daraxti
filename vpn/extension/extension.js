import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import * as QuickSettings from 'resource:///org/gnome/shell/ui/quickSettings.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const MODES = [
    ['auto', 'Avtomatik'],
    ['warp', 'WARP (tez)'],
    ['riseup', 'Riseup'],
    ['riseup-fr', 'Riseup: Fransiya'],
    ['riseup-nl', 'Riseup: Niderlandiya'],
    ['riseup-ca', 'Riseup: Kanada'],
    ['riseup-us', 'Riseup: AQSH'],
    ['tor', 'Tor (anonim, sekin)'],
    ['uchlik', '3 VPN ustma-ust'],
];
const NAMES = {warp: 'WARP', riseup: 'Riseup', tor: 'Tor'};
const STATUS = '/run/vpn-panel/status.json';
const UNITS = MODES.map(([m]) => `vpn-panel-${m}.service`);

const VpnToggle = GObject.registerClass(
class VpnToggle extends QuickSettings.QuickMenuToggle {
    _init() {
        super._init({title: 'VPN', iconName: 'network-vpn-symbolic', toggleMode: false});
        this._modeFile = GLib.build_filenamev([GLib.get_user_config_dir(), 'vpn-panel-mode']);
        this._mode = this._loadMode();
        this._busy = false;
        this._items = new Map();
        this.menu.setHeader('network-vpn-symbolic', 'VPN');
        for (const [mode, label] of MODES) {
            const item = new PopupMenu.PopupMenuItem(label);
            item.connect('activate', () => this._start(mode));
            this.menu.addMenuItem(item);
            this._items.set(mode, item);
        }
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        this.menu.addAction("O'chirish", () => this._stop());
        this.connect('clicked', () => this.checked ? this._stop() : this._start(this._mode));
    }

    _loadMode() {
        try {
            const mode = new TextDecoder().decode(GLib.file_get_contents(this._modeFile)[1]).trim();
            return MODES.some(([m]) => m === mode) ? mode : 'auto';
        } catch {
            return 'auto';
        }
    }

    _start(mode) {
        this._mode = mode;
        try {
            GLib.file_set_contents(this._modeFile, mode);
        } catch (e) {
            console.warn(`vpn-panel: ${e.message}`);
        }
        this._systemctl(['start', `vpn-panel-${mode}.service`]);
    }

    _stop() {
        this._systemctl(['stop', ...UNITS]);
    }

    _systemctl(args) {
        if (this._busy)
            return;
        this._busy = true;
        this.subtitle = args[0] === 'stop' ? "O'chirilmoqda…" : 'Ulanmoqda…';
        try {
            const proc = Gio.Subprocess.new(['systemctl', ...args],
                Gio.SubprocessFlags.STDERR_PIPE | Gio.SubprocessFlags.STDOUT_SILENCE);
            proc.communicate_utf8_async(null, null, (p, res) => {
                this._busy = false;
                try {
                    const [, , err] = p.communicate_utf8_finish(res);
                    if (!p.get_successful())
                        Main.notifyError('VPN', err?.trim() || 'Buyruq bajarilmadi');
                } catch (e) {
                    Main.notifyError('VPN', e.message);
                }
            });
        } catch (e) {
            this._busy = false;
            Main.notifyError('VPN', e.message);
        }
    }

    update(st) {
        if (this._busy)
            return;
        this.checked = st !== null;
        const name = (st?.vpn === 'uchlik' ? '3 VPN' : NAMES[st?.vpn?.split('-')[0]]) ?? '';
        if (!st)
            this.subtitle = null;
        else if (st.state === 'connected')
            this.subtitle = st.loc ? `${name} · ${st.loc}` : name;
        else
            this.subtitle = `${name} ulanmoqda…`;
        this.menu.setHeader('network-vpn-symbolic', 'VPN',
            !st ? "O'chirilgan" : st.state === 'connected' ? `${name}: ${st.ip}` : st.error || 'Ulanmoqda…');
        for (const [mode, item] of this._items) {
            item.setOrnament(mode === (st?.mode ?? this._mode)
                ? PopupMenu.Ornament.DOT : PopupMenu.Ornament.NONE);
        }
    }
});

const VpnIndicator = GObject.registerClass(
class VpnIndicator extends QuickSettings.SystemIndicator {
    _init() {
        super._init();
        this._icon = this._addIndicator();
        this._icon.iconName = 'network-vpn-symbolic';
        this._icon.visible = false;
        this.toggle = new VpnToggle();
        this.quickSettingsItems.push(this.toggle);
    }

    update(st) {
        this._icon.visible = st?.state === 'connected';
        this.toggle.update(st);
    }
});

export default class VpnPanelExtension extends Extension {
    enable() {
        this._indicator = new VpnIndicator();
        Main.panel.statusArea.quickSettings.addExternalIndicator(this._indicator);
        this._placed = false;
        this._file = Gio.File.new_for_path(STATUS);
        this._poll();
        this._timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 2, () => {
            this._poll();
            return GLib.SOURCE_CONTINUE;
        });
    }

    // The Bluetooth button may be created after us, so retry until it exists.
    _placeNextToBluetooth() {
        const {quickSettings} = Main.panel.statusArea;
        const anchor = quickSettings._bluetooth?.quickSettingsItems?.[0];
        const toggle = this._indicator.toggle;
        const parent = toggle.get_parent();
        if (this._placed || !anchor || !parent || anchor.get_parent() !== parent)
            return;
        parent.set_child_above_sibling(toggle, anchor);
        this._placed = true;
    }

    _poll() {
        this._placeNextToBluetooth();
        this._file.load_contents_async(null, (f, res) => {
            let st = null;
            try {
                st = JSON.parse(new TextDecoder().decode(f.load_contents_finish(res)[1]));
            } catch {
                // No status file: the VPN is off.
            }
            this._indicator?.update(st);
        });
    }

    disable() {
        GLib.source_remove(this._timer);
        this._timer = null;
        this._indicator.quickSettingsItems.forEach(i => i.destroy());
        this._indicator.destroy();
        this._indicator = null;
        this._file = null;
    }
}
