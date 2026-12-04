import re
import time

from src.common.caveats import DRY_RUN_CAVEAT
from src.common.errors import ProjectError, SafetyError
from src.common.fsutil import new_run_id, utc_iso
from src.network import shaping

EVIDENCE_DRY_RUN = "not_evidence_dry_run"
EVIDENCE_BASELINE = "real_baseline_no_cap_needed"
EVIDENCE_OPERATOR = "operator_reported_not_tool_verified"
EVIDENCE_VERIFIED = "tool_verified_pf_dummynet_configuration"
EVIDENCE_VERIFIED_ADB = "tool_verified_android_ingress_rate_limit"
EVIDENCE_VERIFIED_ADB_PF = "tool_verified_android_ingress_rate_limit_and_pf_dummynet_loss"
EVIDENCE_NONE = "none_run_did_not_complete"

TOOL_VERIFIED_EVIDENCE = (EVIDENCE_VERIFIED, EVIDENCE_VERIFIED_ADB, EVIDENCE_VERIFIED_ADB_PF)
REAL_EVIDENCE = (EVIDENCE_BASELINE, EVIDENCE_OPERATOR) + TOOL_VERIFIED_EVIDENCE
MIN_ANDROID_SDK_FOR_INGRESS_LIMIT = 33


def build_epoch_plan(profile):
    plan = []
    offset = 0.0
    for index, epoch in enumerate(profile["epochs"]):
        plan.append(
            {
                "index": index,
                "duration_seconds": float(epoch["duration_seconds"]),
                "target_bandwidth_mbps": epoch["bandwidth_mbps"],
                "target_loss_percent": epoch.get("loss_percent"),
                "planned_offset_s": offset,
                "planned_end_offset_s": offset + float(epoch["duration_seconds"]),
            }
        )
        offset += float(epoch["duration_seconds"])
    return plan


def restriction_label(epoch):
    parts = []
    if epoch.get("target_bandwidth_mbps") is not None:
        parts.append("{} Mbps".format(epoch["target_bandwidth_mbps"]))
    if epoch.get("target_loss_percent") is not None:
        parts.append("loss {:g}%".format(epoch["target_loss_percent"]))
    return " + ".join(parts) or "unrestricted"


def outcome(status, confirmed, detail, commands, **extra):
    result = {"status": status, "cap_confirmed": confirmed, "detail": detail, "commands": commands}
    result.update(extra)
    return result


class DryRunExecutor:
    mode = "dry_run"
    shaping_method = "none_dry_run"
    performs_real_waiting = False
    METHODS = ("adb", "macos-pf")

    def __init__(self, e3_config, interface="<interface>", target="<target-ip>", method="adb", serial=None):
        if method not in self.METHODS:
            raise ProjectError("Dry-run method must be one of: {}".format(", ".join(self.METHODS)))
        self.anchor = e3_config["pf_anchor"]
        self.pipe = e3_config["dummynet_pipe_number"]
        self.interface = interface
        self.target = target
        self.method = method
        self.serial = serial
        self.needs_shaping = True

    def no_limit_command(self):
        return " ".join(shaping.ingress_put_argv(self.serial, None))

    def prepare(self, profile):
        self.needs_shaping = profile["kind"] != "baseline"
        if self.method == "adb":
            return outcome("dry_run_not_applied", False, "Command below was NOT executed (it would clear any stale limit).", [self.no_limit_command()])
        if profile["kind"] == "baseline":
            return outcome("dry_run_not_applied", False, "Baseline needs no shaping commands.", [])
        commands = shaping.describe_setup_commands(self.interface, self.target, self.anchor, self.pipe)
        return outcome("dry_run_not_applied", False, "Commands below were NOT executed.", commands)

    def apply_epoch(self, epoch):
        loss = epoch.get("target_loss_percent")
        if self.method == "adb":
            commands = [" ".join(shaping.ingress_put_argv(self.serial, epoch["target_bandwidth_mbps"]))]
            if loss is not None:
                commands.append(shaping.describe_epoch_command(self.pipe, None, loss))
                return outcome("dry_run_not_applied", False, "Commands below were NOT executed.", commands)
            return outcome("dry_run_not_applied", False, "Command below was NOT executed.", commands)
        if epoch["target_bandwidth_mbps"] is None and loss is None:
            return outcome("dry_run_not_applied", False, "Unrestricted epoch; nothing to apply.", [])
        command = shaping.describe_epoch_command(self.pipe, epoch["target_bandwidth_mbps"], loss)
        return outcome("dry_run_not_applied", False, "Command below was NOT executed.", [command])

    def cleanup(self):
        if self.method == "adb":
            return outcome("dry_run_not_applied", False, "Nothing to clean up.", [self.no_limit_command()])
        commands = shaping.describe_cleanup_commands(self.anchor, self.pipe) if self.needs_shaping else []
        return outcome("dry_run_not_applied", False, "Nothing to clean up.", commands)


class BaselineExecutor:
    mode = "baseline_real"
    shaping_method = "none_unrestricted"
    performs_real_waiting = True

    def prepare(self, profile):
        if profile["kind"] != "baseline":
            raise SafetyError("The baseline executor can only run a baseline profile.")
        return outcome("ready", False, "No bandwidth restriction is applied for the baseline.", [])

    def apply_epoch(self, epoch):
        return outcome("no_cap_applied", False, "Baseline epoch, unrestricted.", [])

    def cleanup(self):
        return outcome("nothing_to_clean_up", False, "", [])


class ExternalOperatorExecutor:
    mode = "external_operator"
    shaping_method = "external_shaper_operator_reported"
    performs_real_waiting = True

    def __init__(self, prompt_fn, tell_fn=print):
        self.prompt_fn = prompt_fn
        self.tell_fn = tell_fn

    def prepare(self, profile):
        self.tell_fn(
            "External shaping mode: you control the shaper (Linux bridge/router or similar). This "
            "tool only keeps time and records what you report. It cannot verify any cap."
        )
        return outcome("ready", False, "Waiting for operator-controlled shaper.", [])

    def apply_epoch(self, epoch):
        label = restriction_label(epoch)
        label = "UNRESTRICTED" if label == "unrestricted" else label
        answer = self.prompt_fn(
            "Set your external shaper to {} now, then type 'applied' and press Enter "
            "(anything else records the epoch as NOT applied): ".format(label)
        )
        if answer.strip().lower() == "applied":
            return outcome("operator_reported_applied", False, "Operator reported the shaper was set to {}.".format(label), [])
        return outcome("operator_did_not_confirm", False, "Operator did not confirm the shaper setting.", [])

    def cleanup(self):
        self.tell_fn("Remember to remove the external bandwidth limit when you are finished.")
        return outcome("operator_reminded", False, "", [])


class PfDummynetExecutor:
    mode = "macos_pf_dummynet"
    shaping_method = "macos_pf_dummynet"
    performs_real_waiting = True

    def __init__(self, confirmation, e3_config, runner=shaping.default_runner):
        if not isinstance(confirmation, shaping.ShapingConfirmation):
            raise SafetyError("Real shaping requires an explicit ShapingConfirmation.")
        self.confirmation = confirmation
        self.anchor = e3_config["pf_anchor"]
        self.pipe = e3_config["dummynet_pipe_number"]
        self.runner = runner
        self.pf_token = None
        self.rules_loaded = False
        self.pipe_created = False

    def run_privileged(self, argv, input_text=None):
        return self.runner(["sudo"] + argv, input_text)

    def prepare(self, profile):
        commands = []
        code, out, err = self.run_privileged(["pfctl", "-E"])
        commands.append("sudo pfctl -E")
        if code != 0:
            return outcome("setup_failed", False, "pfctl -E failed: {}".format(err.strip()), commands)
        match = re.search(r"Token\s*:\s*(\d+)", out + err)
        self.pf_token = match.group(1) if match else None
        rules = shaping.pf_rules_text(self.confirmation.interface, self.confirmation.target, self.pipe)
        code, out, err = self.run_privileged(["pfctl", "-a", self.anchor, "-f", "-"], rules)
        commands.append("sudo pfctl -a {} -f - (rules for {} on {})".format(self.anchor, self.confirmation.target, self.confirmation.interface))
        if code != 0:
            return outcome("setup_failed", False, "Loading pf rules failed: {}".format(err.strip()), commands)
        self.rules_loaded = True
        return outcome("ready", False, "pf enabled and dummynet rules loaded into anchor {}.".format(self.anchor), commands)

    def apply_epoch(self, epoch):
        mbps = epoch["target_bandwidth_mbps"]
        loss = epoch.get("target_loss_percent")
        argv = ["dnctl"] + shaping.pipe_config_command(self.pipe, mbps, loss)[1:]
        code, out, err = self.run_privileged(argv)
        commands = ["sudo " + " ".join(argv)]
        if code != 0:
            return outcome("apply_failed", False, "dnctl config failed: {}".format(err.strip()), commands)
        self.pipe_created = True
        code, out, err = self.run_privileged(["dnctl", "pipe", str(self.pipe), "show"])
        commands.append("sudo dnctl pipe {} show".format(self.pipe))
        if code != 0:
            return outcome("apply_unverified", False, "Could not read back the pipe: {}".format(err.strip()), commands)
        measured = shaping.parse_pipe_bandwidth_kbit(out, self.pipe)
        if measured is None:
            return outcome("apply_unverified", False, "Could not parse the pipe bandwidth from dnctl output.", commands)
        expected_loss = shaping.loss_fraction(loss)
        measured_loss = shaping.parse_pipe_loss_fraction(out, self.pipe)
        if measured_loss is None or abs(measured_loss - expected_loss) > 0.0005:
            return outcome("apply_unverified", False, "dnctl reports packet loss rate {}, expected {}.".format(measured_loss, expected_loss), commands)
        if loss is not None:
            if mbps is None and measured != 0.0:
                return outcome("apply_unverified", False, "dnctl reports {} Kbit/s but this epoch should have no bandwidth cap.".format(measured), commands)
            if mbps is not None and abs(measured - shaping.kbit_value(mbps)) > max(1.0, 0.01 * shaping.kbit_value(mbps)):
                return outcome("apply_unverified", False, "dnctl reports {} Kbit/s, expected {}.".format(measured, shaping.kbit_value(mbps)), commands)
            return outcome(
                "applied_verified",
                True,
                "dnctl pipe {} reports packet loss rate {:.4f} ({:g}%) with {} (configuration verified; traffic path attested by operator).".format(
                    self.pipe, measured_loss, loss, "no bandwidth cap" if mbps is None else "{} Kbit/s".format(measured)
                ),
                commands,
            )
        if mbps is None:
            if measured == 0.0:
                return outcome("applied_verified", True, "dnctl pipe {} reports unlimited (no cap; configuration verified).".format(self.pipe), commands)
            return outcome("apply_unverified", False, "dnctl reports {} Kbit/s but this epoch should be unrestricted.".format(measured), commands)
        expected = shaping.kbit_value(mbps)
        if abs(measured - expected) > max(1.0, 0.01 * expected):
            return outcome(
                "apply_unverified", False, "dnctl reports {} Kbit/s, expected {}.".format(measured, expected), commands
            )
        return outcome(
            "applied_verified",
            True,
            "dnctl pipe {} reports {} Kbit/s (configuration verified; traffic path attested by operator).".format(self.pipe, measured),
            commands,
        )

    def cleanup(self):
        commands = []
        problems = []
        steps = []
        if self.rules_loaded:
            steps.append(["pfctl", "-a", self.anchor, "-F", "all"])
        if self.pipe_created:
            steps.append(["dnctl", "pipe", str(self.pipe), "delete"])
        if self.pf_token:
            steps.append(["pfctl", "-X", self.pf_token])
        for argv in steps:
            code, out, err = self.run_privileged(argv)
            commands.append("sudo " + " ".join(argv))
            if code != 0:
                problems.append("{} failed: {}".format(" ".join(argv), err.strip()))
        if problems:
            return outcome("cleanup_failed", False, "; ".join(problems), commands)
        return outcome("cleaned_up", False, "Anchor rules, pipe and pf enable token released.", commands)


class AdbIngressRateLimitExecutor:
    mode = "android_ingress_rate_limit"
    shaping_method = "android_settings_ingress_rate_limit"
    performs_real_waiting = True

    def __init__(self, serial=None, runner=shaping.default_runner, clock=time.time):
        self.serial = serial
        self.runner = runner
        self.clock = clock

    def adb(self, *args):
        argv = shaping.adb_argv(self.serial, *args)
        code, out, err = self.runner(argv, None)
        return code, (out or "").strip(), (err or "").strip(), " ".join(argv)

    def read_setting(self):
        code, out, err, command = self.adb("shell", "settings", "get", "global", shaping.INGRESS_SETTING)
        if code != 0:
            return None, command, err
        return shaping.parse_ingress_setting(out), command, out

    def set_and_verify(self, mbps):
        expected = shaping.ingress_bytes_per_second(mbps)
        commands = []
        code, out, err, command = self.adb("shell", "settings", "put", "global", shaping.INGRESS_SETTING, str(expected))
        commands.append(command)
        if code != 0:
            return outcome("apply_failed", False, "settings put failed: {}".format(err or out), commands)
        value, command, raw = self.read_setting()
        commands.append(command)
        if value is None:
            return outcome("apply_unverified", False, "Could not read the setting back ({}).".format(raw), commands)
        if value != expected:
            return outcome("apply_unverified", False, "Phone reports {} bytes/s, expected {}.".format(value, expected), commands)
        label = "no limit (-1)" if expected == shaping.NO_LIMIT else "{} bytes/s ({} Mbit/s)".format(expected, mbps)
        return outcome("applied_verified", True, "Phone setting verified: {}.".format(label), commands)

    def list_devices(self):
        argv = shaping.adb_argv(None, "devices")
        code, out, err = self.runner(argv, None)
        out, err, command = (out or "").strip(), (err or "").strip(), " ".join(argv)
        if code != 0:
            return None, command, err
        serials = []
        for line in out.splitlines()[1:]:
            parts = line.split()
            if len(parts) >= 2 and parts[1] == "device":
                serials.append(parts[0])
        return serials, command, out

    def phone_clock_offset(self):
        before = self.clock()
        code, out, err, command = self.adb("shell", "echo $EPOCHREALTIME")
        after = self.clock()
        try:
            phone = float(out)
        except ValueError:
            code, out, err, command = self.adb("shell", "date", "+%s")
            after = self.clock()
            try:
                phone = float(out)
            except ValueError:
                return None, command
        return phone - (before + after) / 2.0, command

    def prepare(self, profile):
        commands = []
        serials, command, detail = self.list_devices()
        commands.append(command)
        if serials is None:
            return outcome("setup_failed", False, "adb devices failed: {}".format(detail), commands)
        if self.serial:
            if self.serial not in serials:
                return outcome("setup_failed", False, "Device {} is not attached and authorised (adb devices: {}).".format(self.serial, ", ".join(serials) or "none"), commands)
        elif len(serials) != 1:
            return outcome(
                "setup_failed",
                False,
                "Exactly one authorised Android device must be attached (found {}: {}). Connect only the receiving companion phone or pass --serial.".format(len(serials), ", ".join(serials) or "none"),
                commands,
            )
        else:
            self.serial = serials[0]
        phone = {"serial": self.serial}
        for key, prop in (("model", "ro.product.model"), ("android_release", "ro.build.version.release"), ("sdk", "ro.build.version.sdk")):
            code, out, err, command = self.adb("shell", "getprop", prop)
            commands.append(command)
            phone[key] = out if code == 0 else None
        phone["warning"] = None
        previous, command, raw = self.read_setting()
        commands.append(command)
        phone["previous_ingress_rate_limit_bytes_per_second"] = previous
        offset, command = self.phone_clock_offset()
        commands.append(command)
        phone["clock_offset_s"] = offset
        phone["clock_offset_note"] = "phone clock minus this computer's clock, in seconds, measured over adb at setup"
        cleared = self.set_and_verify(None)
        commands.extend(cleared["commands"])
        if not cleared["cap_confirmed"]:
            return outcome("setup_failed", False, "Could not clear the ingress limit before the run: {}".format(cleared["detail"]), commands, phone=phone)
        try:
            sdk = int(phone["sdk"] or "")
        except ValueError:
            sdk = None
        if sdk is None or sdk < MIN_ANDROID_SDK_FOR_INGRESS_LIMIT:
            phone["warning"] = "The ingress rate limit is only enforced on Android 13 (SDK 33) or newer; this phone reports SDK {}.".format(phone["sdk"] or "unknown")
            return outcome(
                "setup_failed",
                False,
                "Refusing to run: the ingress rate limit needs Android 13 (SDK 33) or newer and this phone reports SDK {}. The setting could be written but the cap would not be enforced, so the run would not be evidence.".format(phone["sdk"] or "unknown"),
                commands,
                phone=phone,
            )
        detail = "Phone {} ({}, Android {}) ready; previous setting {}; no limit verified.".format(
            phone["serial"], phone["model"], phone["android_release"], "unset" if previous == shaping.NO_LIMIT else previous
        )
        return outcome("ready", False, detail, commands, phone=phone)

    def apply_epoch(self, epoch):
        if epoch.get("target_loss_percent") is not None:
            return outcome(
                "apply_failed",
                False,
                "Android has no setting for added packet loss; --mode adb can only cap bandwidth. Use --mode adb-pf (this Mac as the phone's Wi-Fi gateway).",
                [],
            )
        return self.set_and_verify(epoch["target_bandwidth_mbps"])

    def cleanup(self):
        if not self.serial:
            return outcome("nothing_to_clean_up", False, "No device was selected.", [])
        result = self.set_and_verify(None)
        if result["cap_confirmed"]:
            return outcome("cleaned_up", False, "Ingress limit removed (-1) and verified.", result["commands"])
        return outcome("cleanup_failed", False, "Could not remove the ingress limit: {}. Run: adb shell settings put global {} -1".format(result["detail"], shaping.INGRESS_SETTING), result["commands"])


class AdbCapPfLossExecutor:
    mode = "android_ingress_rate_limit_and_pf_dummynet_loss"
    shaping_method = "android_settings_ingress_rate_limit+macos_pf_dummynet_plr"
    performs_real_waiting = True

    def __init__(self, adb_executor, pf_executor):
        self.adb_executor = adb_executor
        self.pf_executor = pf_executor

    def set_loss(self, loss_percent):
        return self.pf_executor.apply_epoch({"target_bandwidth_mbps": None, "target_loss_percent": loss_percent})

    def prepare(self, profile):
        phone_setup = self.adb_executor.prepare(profile)
        phone = phone_setup.get("phone")
        commands = list(phone_setup["commands"])
        if phone_setup["status"] == "setup_failed":
            return outcome("setup_failed", False, phone_setup["detail"], commands, phone=phone)
        gateway_setup = self.pf_executor.prepare(profile)
        commands.extend(gateway_setup["commands"])
        if gateway_setup["status"] == "setup_failed":
            return outcome("setup_failed", False, gateway_setup["detail"], commands, phone=phone)
        cleared = self.set_loss(None)
        commands.extend(cleared["commands"])
        if not cleared["cap_confirmed"]:
            return outcome("setup_failed", False, "Could not create the loss pipe without loss: {}".format(cleared["detail"]), commands, phone=phone)
        detail = "{} {} Loss pipe verified at no loss; it only matches packets leaving {} towards {}.".format(
            phone_setup["detail"], gateway_setup["detail"], self.pf_executor.confirmation.interface, self.pf_executor.confirmation.target
        )
        return outcome("ready", False, detail, commands, phone=phone)

    def apply_epoch(self, epoch):
        cap = self.adb_executor.set_and_verify(epoch["target_bandwidth_mbps"])
        if not cap["cap_confirmed"]:
            return cap
        loss = self.set_loss(epoch.get("target_loss_percent"))
        commands = cap["commands"] + loss["commands"]
        if not loss["cap_confirmed"]:
            return outcome(loss["status"], False, loss["detail"], commands)
        return outcome("applied_verified", True, "{} {}".format(cap["detail"], loss["detail"]), commands)

    def cleanup(self):
        phone = self.adb_executor.cleanup()
        gateway = self.pf_executor.cleanup()
        commands = phone["commands"] + gateway["commands"]
        failed = [r["detail"] for r in (phone, gateway) if r["status"] == "cleanup_failed"]
        if failed:
            return outcome("cleanup_failed", False, "; ".join(failed), commands)
        return outcome("cleaned_up", False, "Phone ingress limit removed and verified; pf anchor rules, pipe and pf enable token released.", commands)


def check_loss_path(pf_executor, runner=shaping.default_runner, log=print, phone_serial=None, use_phone=False, phone_ipv4_only=False):
    target = pf_executor.confirmation.target
    phone_families = []

    def phone_ping(tool, address):
        code, out, err = runner(shaping.phone_ping_argv(phone_serial, tool, address), None)
        return shaping.parse_ping_received(out)

    def phone_round(stage):
        results = {}
        for family, tool, address in phone_families:
            results[family] = phone_ping(tool, address)
            log("  phone pings the Internet over {} ({}): {}".format(family, stage, text(results[family])))
        return results

    def ping():
        code, out, err = runner(shaping.ping_argv(target), None)
        return shaping.parse_ping_received(out)

    def text(result):
        return "no ping summary" if result is None else "{} of {} answered".format(result[1], result[0])

    before = ping()
    log("  ping without any rule: {}".format(text(before)))
    if before is None or before[1] < 3:
        return False, "The phone at {} does not answer ping from this Mac even without any restriction ({}). Is it awake and joined to this Mac's shared Wi-Fi?".format(target, text(before))
    phone_blocked = {}
    if use_phone:
        for family, tool, address in shaping.PHONE_PING_TARGETS:
            if phone_ipv4_only and family != "IPv4":
                log("  phone pings the Internet over {}: not tested here (--ipv4-only)".format(family))
                continue
            result = phone_ping(tool, address)
            log("  phone pings the Internet over {} (no rule): {}".format(family, text(result)))
            if result is not None and result[1] >= 2:
                phone_families.append((family, tool, address))
        if not any(family == "IPv4" for family, _, _ in phone_families):
            return False, "The phone cannot ping the Internet (1.1.1.1) through this Mac even without any restriction. Does the Mac's shared Wi-Fi have Internet?"
    blocked = after = None
    try:
        setup = pf_executor.prepare({"kind": "dip_restriction"})
        if setup["status"] == "setup_failed":
            return False, "pf setup failed: {}".format(setup["detail"])
        full = pf_executor.apply_epoch({"target_bandwidth_mbps": None, "target_loss_percent": 100})
        if not full["cap_confirmed"]:
            return False, "Could not set and read back a 100 % loss pipe: {}".format(full["detail"])
        blocked = ping()
        log("  ping with the pipe dropping 100 %: {}".format(text(blocked)))
        phone_blocked = phone_round("pipe dropping 100 %")
        cleared = pf_executor.apply_epoch({"target_bandwidth_mbps": None, "target_loss_percent": None})
        if not cleared["cap_confirmed"]:
            return False, "Could not set the pipe back to no loss: {}".format(cleared["detail"])
        after = ping()
        log("  ping with the pipe at no loss: {}".format(text(after)))
    finally:
        cleanup = pf_executor.cleanup()
        if cleanup["status"] == "cleanup_failed":
            log("  WARNING: cleanup failed: {}".format(cleanup["detail"]))
    if blocked is None or blocked[1] != 0:
        return False, (
            "With the pipe set to drop 100 %, the phone still answered ({}). The pf dummynet rule is not applied to the "
            "traffic from this Mac to the phone, so added loss would NOT reach the call. Do not record loss sessions this way."
        ).format(text(blocked))
    if after is None or after[1] < 3:
        return False, "The phone stopped answering after the pipe was set back to no loss ({}).".format(text(after))
    for family, result in phone_blocked.items():
        if result is None or result[1] != 0:
            return False, (
                "With the pipe set to drop 100 %, the phone still got {} replies from the Internet ({}). Traffic entering the phone "
                "over {} does not cross the pipe, so added loss would NOT reach the call. Do not record loss sessions this way."
            ).format(family, text(result), family)
    detail = "Loss path verified: {} without rule, {} at 100 % loss, {} after removing the loss.".format(text(before), text(blocked), text(after))
    if phone_blocked:
        detail += " Replies from the Internet to the phone were blocked at 100 % loss over: {}.".format(", ".join(sorted(phone_blocked)))
    return True, detail


def sleep_with_progress(seconds, sleeper, log, label):
    remaining = float(seconds)
    next_report = 10.0
    elapsed = 0.0
    while remaining > 0:
        step = min(1.0, remaining)
        sleeper(step)
        remaining -= step
        elapsed += step
        if elapsed >= next_report:
            log("  {} ... {:.0f}s elapsed, {:.0f}s remaining".format(label, elapsed, remaining))
            next_report += 10.0


def classify_evidence(executor, epoch_records, status):
    if executor.mode == "dry_run":
        return EVIDENCE_DRY_RUN
    if status != "completed":
        return EVIDENCE_NONE
    if executor.mode == "baseline_real":
        return EVIDENCE_BASELINE
    if executor.mode == "external_operator":
        reported = all(r["status"] == "operator_reported_applied" for r in epoch_records)
        return EVIDENCE_OPERATOR if reported else EVIDENCE_NONE
    if executor.mode == "macos_pf_dummynet":
        verified = all(r["cap_confirmed"] for r in epoch_records)
        return EVIDENCE_VERIFIED if verified else EVIDENCE_NONE
    if executor.mode == "android_ingress_rate_limit":
        verified = bool(epoch_records) and all(r["cap_confirmed"] for r in epoch_records)
        return EVIDENCE_VERIFIED_ADB if verified else EVIDENCE_NONE
    if executor.mode == "android_ingress_rate_limit_and_pf_dummynet_loss":
        verified = bool(epoch_records) and all(r["cap_confirmed"] for r in epoch_records)
        return EVIDENCE_VERIFIED_ADB_PF if verified else EVIDENCE_NONE
    return EVIDENCE_NONE


def run_profile(profile, executor, content_category, clock=time.time, sleeper=time.sleep, log=print, capture_file=None, notes=None, session_label=None):
    plan = build_epoch_plan(profile)
    run_id = new_run_id("e3")
    started = clock()
    manifest = {
        "experiment": "E3",
        "run_id": run_id,
        "session_label": session_label,
        "profile_id": profile["id"],
        "profile_kind": profile["kind"],
        "content_category": content_category,
        "mode": executor.mode,
        "shaping_method": executor.shaping_method,
        "status": "running",
        "start_time_utc": utc_iso(),
        "start_epoch_s": started,
        "end_time_utc": None,
        "end_epoch_s": None,
        "bandwidth_cap_confirmed": False,
        "evidence_class": EVIDENCE_NONE,
        "capture_file": capture_file,
        "operator_notes": notes,
        "caveat": DRY_RUN_CAVEAT if executor.mode == "dry_run" else None,
        "phone": None,
        "setup": None,
        "cleanup": None,
        "epochs": [],
    }
    status = "completed"
    try:
        setup = executor.prepare(profile)
        manifest["phone"] = setup.pop("phone", None)
        manifest["setup"] = setup
        if setup["status"] == "setup_failed":
            status = "setup_failed"
            log("Setup failed: {}".format(setup["detail"]))
        else:
            for epoch in plan:
                record = dict(epoch)
                record["start_time_utc"] = utc_iso()
                record["epoch_start_s"] = clock()
                result = executor.apply_epoch(epoch)
                record["applied_time_utc"] = utc_iso()
                record["applied_epoch_s"] = clock()
                record.update({"status": result["status"], "cap_confirmed": result["cap_confirmed"], "detail": result["detail"], "commands": result["commands"]})
                manifest["epochs"].append(record)
                log(
                    "Epoch {} ({}): target {} -> {}".format(
                        epoch["index"],
                        "{:.0f}s".format(epoch["duration_seconds"]),
                        restriction_label(epoch),
                        result["status"],
                    )
                )
                if result["status"] in ("apply_failed", "apply_unverified", "operator_did_not_confirm"):
                    status = "aborted_epoch_not_confirmed"
                    record["end_time_utc"] = utc_iso()
                    record["epoch_end_s"] = clock()
                    break
                if executor.performs_real_waiting:
                    sleep_with_progress(epoch["duration_seconds"], sleeper, log, "epoch {}".format(epoch["index"]))
                record["end_time_utc"] = utc_iso()
                record["epoch_end_s"] = clock()
    except KeyboardInterrupt:
        status = "interrupted"
        log("Interrupted. Cleaning up.")
    except ProjectError as error:
        status = "error: {}".format(error)
    finally:
        manifest["cleanup"] = executor.cleanup()
    if executor.mode == "dry_run" and status == "completed":
        status = "dry_run_completed_nothing_applied"
    ended = clock()
    manifest["status"] = status
    manifest["end_time_utc"] = utc_iso()
    manifest["end_epoch_s"] = ended
    manifest["evidence_class"] = classify_evidence(
        executor, manifest["epochs"], "completed" if status == "completed" else status
    )
    manifest["bandwidth_cap_confirmed"] = manifest["evidence_class"] in TOOL_VERIFIED_EVIDENCE and profile["kind"] != "baseline"
    return manifest
