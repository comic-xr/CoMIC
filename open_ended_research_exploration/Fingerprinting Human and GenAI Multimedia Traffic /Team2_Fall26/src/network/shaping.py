import ipaddress
import re
import subprocess
from dataclasses import dataclass

from src.common.errors import SafetyError

CONFIRMATION_PHRASE = "APPLY {interface} {target}"
INGRESS_SETTING = "ingress_rate_limit_bytes_per_second"
NO_LIMIT = -1


def kbit_value(mbps):
    return max(1, int(round(mbps * 1000)))


def ingress_bytes_per_second(mbps):
    if mbps is None:
        return NO_LIMIT
    return max(1, int(round(mbps * 1_000_000 / 8)))


def parse_ingress_setting(text):
    value = (text or "").strip()
    if value in ("", "null"):
        return NO_LIMIT
    try:
        return int(value)
    except ValueError:
        return None


def adb_argv(serial, *args):
    argv = ["adb"]
    if serial:
        argv += ["-s", serial]
    return argv + list(args)


def ingress_put_argv(serial, mbps):
    return adb_argv(serial, "shell", "settings", "put", "global", INGRESS_SETTING, str(ingress_bytes_per_second(mbps)))


def ingress_get_argv(serial):
    return adb_argv(serial, "shell", "settings", "get", "global", INGRESS_SETTING)


def describe_adb_commands(plan, serial=None):
    return [" ".join(ingress_put_argv(serial, epoch["target_bandwidth_mbps"])) for epoch in plan]


def pf_rules_text(interface, target, pipe_number):
    rules = "dummynet out quick on {i} from any to {t} pipe {p}\n".format(i=interface, t=target, p=pipe_number)
    if interface.startswith("bridge"):
        rules += "dummynet out quick on {i} inet6 from any to any pipe {p}\n".format(i=interface, p=pipe_number)
    return rules


def loss_fraction(loss_percent):
    return 0.0 if loss_percent is None else float(loss_percent) / 100.0


def pipe_config_command(pipe_number, mbps, loss_percent=None):
    bandwidth = "0" if mbps is None else "{}Kbit/s".format(kbit_value(mbps))
    argv = ["dnctl", "pipe", str(pipe_number), "config", "bw", bandwidth]
    if loss_percent is not None:
        argv += ["plr", "{:.4f}".format(loss_fraction(loss_percent))]
    return argv


def describe_setup_commands(interface, target, anchor, pipe_number):
    return [
        "sudo pfctl -E",
        "sudo pfctl -a {} -f - <<'RULES'\n{}RULES".format(anchor, pf_rules_text(interface, target, pipe_number)),
    ]


def describe_epoch_command(pipe_number, mbps, loss_percent=None):
    return "sudo " + " ".join(pipe_config_command(pipe_number, mbps, loss_percent))


def describe_cleanup_commands(anchor, pipe_number):
    return [
        "sudo pfctl -a {} -F all".format(anchor),
        "sudo dnctl pipe {} delete".format(pipe_number),
        "sudo pfctl -X <token printed by pfctl -E>",
    ]


@dataclass(frozen=True)
class ShapingConfirmation:
    interface: str
    target: str


def validate_target_address(target):
    try:
        address = ipaddress.ip_address(target)
    except ValueError:
        raise SafetyError("The shaping target must be a single IP address, got '{}'.".format(target))
    if address.is_unspecified or address.is_loopback or address.is_multicast:
        raise SafetyError("Refusing to shape unspecified, loopback or multicast address {}.".format(target))
    return str(address)


def validate_interface_name(interface):
    if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9]{0,14}", interface or ""):
        raise SafetyError("The interface name '{}' is not valid (example: en0).".format(interface))
    return interface


def default_runner(argv, input_text=None):
    completed = subprocess.run(argv, input=input_text, capture_output=True, text=True)
    return completed.returncode, completed.stdout, completed.stderr


def route_interface_for(target, runner=default_runner):
    code, out, err = runner(["route", "-n", "get", target], None)
    if code != 0:
        return None
    match = re.search(r"interface:\s*(\S+)", out)
    return match.group(1) if match else None


def confirm_shaping_target(interface, target, input_fn, runner=default_runner):
    interface = validate_interface_name(interface)
    target = validate_target_address(target)
    routed = route_interface_for(target, runner)
    if routed is not None and routed != interface:
        raise SafetyError(
            "The Mac routes {} via {}, not {}. Shaping {} would not touch that traffic. Choose "
            "the interface that actually carries the traffic, or use an external bridge or router.".format(
                target, routed, interface, interface
            )
        )
    phrase = CONFIRMATION_PHRASE.format(interface=interface, target=target)
    answer = input_fn(
        "This will use sudo to change macOS packet-filter and dummynet settings for traffic "
        "to/from {t} on {i}.\nThe tool cannot verify that the phone's call traffic crosses this "
        "Mac.\nType exactly '{p}' to continue: ".format(t=target, i=interface, p=phrase)
    )
    if answer.strip() != phrase:
        raise SafetyError("Confirmation phrase did not match. Nothing was changed.")
    return ShapingConfirmation(interface=interface, target=target)


def parse_pipe_bandwidth_kbit(show_output, pipe_number):
    for line in show_output.splitlines():
        if line.strip().startswith("{:05d}".format(pipe_number)):
            if "unlimited" in line:
                return 0.0
            match = re.search(r"([\d.]+)\s*([KMG]?)bit/s", line)
            if match:
                value = float(match.group(1))
                factor = {"": 1e-3, "K": 1.0, "M": 1e3, "G": 1e6}[match.group(2)]
                return value * factor
    return None


def parse_pipe_loss_fraction(show_output, pipe_number):
    lines = show_output.splitlines()
    for position, line in enumerate(lines):
        if line.strip().startswith("{:05d}".format(pipe_number)):
            block = [line]
            for following in lines[position + 1:]:
                if re.match(r"\s*\d{5}:", following):
                    break
                block.append(following)
            match = re.search(r"plr\s+([\d.]+)", " ".join(block))
            return float(match.group(1)) if match else 0.0
    return None


def ping_argv(target, count=5):
    return ["ping", "-n", "-c", str(count), "-i", "0.3", "-W", "1000", "-t", str(count + 4), target]


def parse_ping_received(output):
    match = re.search(r"(\d+)\s+packets transmitted,\s+(\d+)\s+(?:packets )?received", output or "")
    return (int(match.group(1)), int(match.group(2))) if match else None


PHONE_PING_TARGETS = (("IPv4", "ping", "1.1.1.1"), ("IPv6", "ping6", "2606:4700:4700::1111"))


def phone_ping_argv(serial, tool, address, count=3):
    return adb_argv(serial, "shell", tool, "-c", str(count), "-W", "2", address)
