from __future__ import annotations

from typing import Any

from ambientgen.rng import rng_for
from ambientgen.theory import clamp, fit_to_range, midi_to_hz, scale_midi

INSTRUMENT_ORDER = {
    "drone": 10,
    "pad": 20,
    "pulse": 30,
    "melody": 35,
    "shimmer": 40,
    "percussion": 50,
    "texture": 60,
    "master": 900,
}


def _overlaps(event: dict[str, Any], start: float, end: float) -> bool:
    event_end = float(event["start_s"]) + float(event["duration_s"])
    return float(event["start_s"]) < end and event_end > start


def build_events(
    config: dict[str, Any],
    sections: list[dict[str, Any]],
    harmony: list[dict[str, Any]],
    motif_instances: list[dict[str, Any]],
    rhythm_plan: dict[str, Any],
    palette: dict[str, Any],
    signature: dict[str, Any],
    character_biases: dict[str, float],
) -> list[dict[str, Any]]:
    duration = float(config["duration_s"])
    seed = int(config["seed"])
    events: list[dict[str, Any]] = []
    stable = 0

    def add(
        instrument: str,
        start: float,
        event_duration: float,
        params: dict[str, Any],
        section_id: str | None = None,
    ) -> None:
        nonlocal stable
        start = max(0.0, start)
        event_duration = min(event_duration, duration - start)
        if event_duration <= 0.01:
            return
        events.append(
            {
                "instrument": instrument,
                "start_s": round(start, 6),
                "duration_s": round(event_duration, 6),
                "params": params,
                "stable_index": stable,
                "section_id": section_id,
            }
        )
        stable += 1

    controls = [section["controls"] for section in sections]
    avg_brightness = sum(float(item["brightness"]) for item in controls) / len(controls)
    avg_space = sum(float(item["space"]) for item in controls) / len(controls)
    family_biases = palette["family_biases"]
    variation_biases = palette["variation_biases"]
    drone_variant = palette["variant_ids"]["drone"]
    drone_amp = clamp(0.050 + character_biases.get("drone_amp", 0.0) * 0.10, 0.025, 0.075)
    for voice, (midi, pan, gain) in enumerate(
        ((int(config["root_midi"]) - 12, 0.31, 1.0), (int(config["root_midi"]) - 5, 0.69, 0.68))
    ):
        add(
            "drone",
            0.0,
            duration,
            {
                "midi": midi,
                "amp": round(drone_amp * gain, 6),
                "frequency_hz": round(midi_to_hz(midi), 6),
                "pan": pan,
                "brightness": round(
                    clamp(avg_brightness + family_biases["brightness"], 0.05, 0.85), 6
                ),
                "reverb_send": round(clamp(0.52 + avg_space * 0.30, 0.55, 0.90), 6),
                "variant": drone_variant,
                "variation": palette["variation"],
                "attack_s": round(8.0 + 8.0 * avg_space + voice * 2.0, 6),
                "release_s": round(12.0 + 10.0 * avg_space, 6),
            },
        )
    if signature["type"] == "drone_change":
        section = next(item for item in sections if item["id"] == signature["section_id"])
        degree = int(signature["parameters"]["pedal_scale_degree"])
        midi = fit_to_range(
            scale_midi(int(config["root_midi"]) - 12, str(config["mode"]), degree), 28, 55
        )
        add(
            "drone",
            float(section["start_s"]),
            float(section["end_s"]) - float(section["start_s"]),
            {
                "midi": midi,
                "amp": 0.032,
                "frequency_hz": round(midi_to_hz(midi), 6),
                "pan": 0.54,
                "brightness": 0.24,
                "reverb_send": 0.78,
                "variant": drone_variant,
                "variation": palette["variation"],
                "attack_s": 6.0,
                "release_s": 9.0,
            },
            section["id"],
        )

    texture_rng = rng_for(seed, "texture")
    for _index, section in enumerate(sections):
        section_duration = float(section["end_s"]) - float(section["start_s"])
        energy = float(section["controls"]["energy"])
        brightness = float(section["controls"]["brightness"])
        motion = float(section["controls"]["motion"])
        amp = 0.004 + 0.005 * energy + 0.002 * family_biases["noise"]
        if (
            signature["type"] in {"texture_exposure", "near_silence"}
            and section["id"] == signature["section_id"]
        ):
            amp *= 1.55
        add(
            "texture",
            float(section["start_s"]),
            section_duration,
            {
                "amp": round(clamp(amp, 0.002, 0.014), 6),
                "pan": round(clamp(0.5 + texture_rng.uniform(-0.08, 0.08), 0.35, 0.65), 6),
                "highpass_hz": round(45 + 45 * (1 - energy), 3),
                "lowpass_hz": round(3400 + 7000 * brightness, 3),
                "reverb_send": round(
                    clamp(0.38 + float(section["controls"]["space"]) * 0.42, 0.50, 0.90), 6
                ),
                "motion": round(motion, 6),
                "variant": palette["variant_ids"]["texture"],
                "variation": palette["variation"],
            },
            section["id"],
        )

    pad_rng = rng_for(seed, "voicing")
    for block in harmony:
        section = next(item for item in sections if item["id"] == block["section_id"])
        energy = float(section["controls"]["energy"])
        brightness = clamp(
            float(section["controls"]["brightness"])
            + family_biases["brightness"]
            + character_biases.get("brightness", 0.0),
            0.05,
            0.9,
        )
        space = clamp(
            float(section["controls"]["space"]) + character_biases.get("space", 0.0), 0.40, 1.0
        )
        exposure = (
            signature["type"] in {"texture_exposure", "near_silence"}
            and section["id"] == signature["section_id"]
        )
        lift = signature["type"] == "register_lift" and section["id"] == signature["section_id"]
        bloom = signature["type"] == "space_bloom" and section["id"] == signature["section_id"]
        freeze = float(block.get("signature_duration_multiplier", 1.0))
        block_duration = min(
            float(section["end_s"]) - float(block["start_s"]), float(block["duration_s"]) * freeze
        )
        overlap = min(5.0, 1.5 + 4.0 * float(config["creative_direction"]["continuity"]))
        for voice, source_midi in enumerate(block["notes_midi"]):
            midi = min(88, int(source_midi) + (12 if lift and source_midi <= 76 else 0))
            voice_amp = (0.026 + 0.022 * energy) / max(1.0, len(block["notes_midi"]) / 3.0)
            if exposure:
                voice_amp *= 0.065
            focus_factor = 1.0 if section["focus"] in {"pad", "balanced"} else 0.80
            reverb_send = clamp(
                0.40
                + 0.43 * space
                + (signature["parameters"].get("send_increase", 0.0) if bloom else 0.0),
                0.45,
                0.95,
            )
            pan_base = (voice + 1) / (len(block["notes_midi"]) + 1)
            width = clamp(
                0.78
                + family_biases["width"]
                + variation_biases["width"]
                + character_biases.get("width", 0.0),
                0.55,
                1.0,
            )
            pan = 0.5 + (pan_base - 0.5) * width + pad_rng.uniform(-0.025, 0.025)
            add(
                "pad",
                float(block["start_s"]),
                block_duration + overlap,
                {
                    "midi": midi,
                    "amp": round(voice_amp * focus_factor, 6),
                    "frequency_hz": round(midi_to_hz(midi), 6),
                    "pan": round(clamp(pan, 0.08, 0.92), 6),
                    "cutoff_hz": round(clamp(700 + 3500 * brightness, 500, 4800), 3),
                    "reverb_send": round(reverb_send, 6),
                    "delay_send": round(
                        clamp(0.04 + space * 0.16 + family_biases["delay"], 0.02, 0.30), 6
                    ),
                    "attack_s": round(
                        clamp(4.5 + 8 * space + variation_biases["attack"] * 8, 3.0, 18.0), 6
                    ),
                    "release_s": round(clamp(7 + 13 * space, 7, 24), 6),
                    "variant": palette["variant_ids"]["pad"],
                    "variation": palette["variation"],
                },
                section["id"],
            )

    pulse_rng = rng_for(seed, "pulse")
    for onset in rhythm_plan["onsets"]:
        section = next(item for item in sections if item["id"] == onset["section_id"])
        energy = float(section["controls"]["energy"])
        progress = (float(onset["start_s"]) - float(section["start_s"])) / max(
            0.01, float(section["end_s"]) - float(section["start_s"])
        )
        fade = 1.0 - 0.65 * progress if section["actions"]["pulse"] in {"fade", "dissolve"} else 1.0
        focus = 1.0 if section["focus"] in {"pulse", "balanced"} else 0.77
        amp = (0.022 + 0.026 * energy) * float(onset["accent"]) * fade * focus
        amp *= 1.0 + character_biases.get("pulse_amp", 0.0)
        add(
            "pulse",
            float(onset["start_s"]),
            float(onset["duration_s"]),
            {
                "midi": onset["midi"],
                "amp": round(clamp(amp, 0.008, 0.055), 6),
                "frequency_hz": round(midi_to_hz(onset["midi"]), 6),
                "pan": round(clamp(0.5 + pulse_rng.uniform(-0.16, 0.16), 0.22, 0.78), 6),
                "cutoff_hz": round(500 + 1800 * float(section["controls"]["brightness"]), 3),
                "reverb_send": round(0.25 + 0.35 * float(section["controls"]["space"]), 6),
                "delay_send": round(
                    clamp(
                        0.06 + family_biases["delay"] + 0.12 * float(section["controls"]["space"]),
                        0.03,
                        0.30,
                    ),
                    6,
                ),
                "variant": palette["variant_ids"]["pulse"],
                "variation": palette["variation"],
            },
            section["id"],
        )

    melody_rng = rng_for(seed, "motif")
    melody_character = config.get("motif", {}).get("character", "breathing")
    for instance in motif_instances:
        section = next(item for item in sections if item["id"] == instance["section_id"])
        focus = 1.0 if section["focus"] == "melody" else 0.80
        echo = instance["action"] == "echo"
        for note in instance["notes"]:
            musical_duration = float(note["duration_s"])
            release = clamp(
                1.5
                + 5.0 * float(section["controls"]["space"])
                + character_biases.get("melody_release", 0.0) * 10,
                1.5,
                10.0,
            )
            amp = (
                (0.024 + 0.017 * float(section["controls"]["energy"]))
                * focus
                * (0.62 if echo else 1.0)
            )
            amp *= 1.0 + character_biases.get("melody_amp", 0.0)
            attack = clamp(0.18 + 1.2 * (1 - float(section["controls"]["motion"])), 0.12, 2.5)
            if melody_character in {"vocal_soft", "breathing", "distant"}:
                attack *= 1.25
            reverb = clamp(
                0.48 + 0.42 * float(section["controls"]["space"]) + (0.06 if echo else 0),
                0.45,
                0.95,
            )
            add(
                "melody",
                float(note["start_s"]),
                musical_duration + min(release, 3.5),
                {
                    "midi": note["midi"],
                    "amp": round(clamp(amp, 0.009, 0.045), 6),
                    "frequency_hz": round(midi_to_hz(note["midi"]), 6),
                    "pan": round(clamp(0.5 + melody_rng.uniform(-0.23, 0.23), 0.18, 0.82), 6),
                    "variant": palette["variant_ids"]["melody"],
                    "variation": palette["variation"],
                    "brightness": round(float(section["controls"]["brightness"]), 6),
                    "vibrato_depth_cents": round(
                        2 + 8 * float(config["creative_direction"]["surprise"]), 6
                    ),
                    "vibrato_rate_hz": round(melody_rng.uniform(4.0, 5.3), 6),
                    "breath_mix": 0.18 if melody_character in {"breathing", "vocal_soft"} else 0.07,
                    "reverb_send": round(reverb, 6),
                    "delay_send": round(0.08 + (0.10 if echo else 0.0), 6),
                    "attack_s": round(attack, 6),
                    "release_s": round(release, 6),
                },
                section["id"],
            )

    if signature["type"] == "modal_color":
        section = next(item for item in sections if item["id"] == signature["section_id"])
        base_midi = fit_to_range(int(config["root_midi"]) + 24, 62, 86)
        midi = base_midi + int(signature["parameters"]["semitone_offset"])
        add(
            "melody",
            float(signature["start_s"]),
            float(signature["end_s"]) - float(signature["start_s"]) + 2.0,
            {
                "midi": midi,
                "amp": 0.022,
                "frequency_hz": round(midi_to_hz(midi), 6),
                "pan": 0.67,
                "variant": palette["variant_ids"]["melody"],
                "variation": palette["variation"],
                "brightness": 0.62,
                "vibrato_depth_cents": 2.0,
                "vibrato_rate_hz": 4.4,
                "breath_mix": 0.05,
                "reverb_send": 0.82,
                "delay_send": 0.14,
                "attack_s": 0.8,
                "release_s": 2.2,
                "is_color_note": True,
            },
            section["id"],
        )

    shimmer_rng = rng_for(seed, "shimmer")
    rate_per_min = clamp(
        0.7 + 2.8 * sum(float(item["controls"]["motion"]) for item in sections) / len(sections),
        0.6,
        3.8,
    )
    rate_per_min *= max(0.5, 1.0 + character_biases.get("shimmer_rate", 0.0))
    cursor = shimmer_rng.expovariate(rate_per_min / 60.0)
    content_end = max(float(item["end_s"]) for item in sections)
    last = -99.0
    while cursor < content_end:
        if cursor - last >= 2.5:
            section = next(
                (
                    item
                    for item in sections
                    if float(item["start_s"]) <= cursor < float(item["end_s"])
                ),
                sections[-1],
            )
            if not (
                signature["type"] == "near_silence" and section["id"] == signature["section_id"]
            ):
                step = shimmer_rng.choice((11, 12, 14, 16, 18, 20))
                midi = fit_to_range(
                    scale_midi(int(config["root_midi"]), str(config["mode"]), step), 67, 96
                )
                shimmer_duration = shimmer_rng.uniform(3.0, 9.0)
                add(
                    "shimmer",
                    cursor,
                    shimmer_duration,
                    {
                        "midi": midi,
                        "amp": round(0.007 + 0.010 * float(section["controls"]["brightness"]), 6),
                        "frequency_hz": round(midi_to_hz(midi), 6),
                        "pan": round(shimmer_rng.uniform(0.15, 0.85), 6),
                        "fm_index": round(0.25 + 0.7 * float(section["controls"]["brightness"]), 6),
                        "reverb_send": round(0.68 + 0.22 * float(section["controls"]["space"]), 6),
                        "delay_send": round(0.08 + 0.15 * float(section["controls"]["space"]), 6),
                        "attack_s": round(shimmer_rng.uniform(0.4, 1.8), 6),
                        "release_s": round(shimmer_rng.uniform(2.5, 6.0), 6),
                        "variant": palette["variant_ids"]["shimmer"],
                        "variation": palette["variation"],
                    },
                    section["id"],
                )
                last = cursor
        cursor += max(2.5, shimmer_rng.expovariate(rate_per_min / 60.0))

    percussion_rng = rng_for(seed, "percussion")
    beat_s = 60.0 / float(config["bpm"])
    for section in sections:
        action = section["actions"]["percussion"]
        if action == "absent" or (
            signature["type"] == "near_silence" and section["id"] == signature["section_id"]
        ):
            continue
        stride_beats = 8 if action == "rare" else 4
        cursor = float(section["start_s"]) + beat_s * stride_beats
        counter = 0
        while cursor < min(float(section["end_s"]), duration * 0.85):
            probability = 0.30 if action == "rare" else 0.46
            if percussion_rng.random() < probability:
                progress = (cursor - float(section["start_s"])) / max(
                    0.1, float(section["end_s"]) - float(section["start_s"])
                )
                fade = 1 - progress * 0.75 if action == "fade" else 1.0
                variant = palette["variant_ids"]["percussion"]
                add(
                    "percussion",
                    cursor,
                    0.8 if variant in {0, 1} else 0.35,
                    {
                        "amp": round(
                            (0.018 + 0.018 * float(section["controls"]["energy"])) * fade, 6
                        ),
                        "variant": variant,
                        "variation": palette["variation"],
                        "pan": round(percussion_rng.uniform(0.30, 0.70), 6),
                        "reverb_send": round(0.28 + 0.38 * float(section["controls"]["space"]), 6),
                    },
                    section["id"],
                )
            counter += 1
            cursor += beat_s * stride_beats

    target_space = float(config["master"]["target_lra_lu"])
    add(
        "master",
        0.0,
        duration,
        {
            "reverb_feedback": round(clamp(0.76 + 0.12 * avg_space, 0.78, 0.91), 6),
            "reverb_cutoff_hz": round(6200 + 3000 * avg_brightness, 3),
            "delay_time_s": round(0.42 + 0.20 * avg_space + family_biases["delay"], 6),
            "delay_feedback": round(clamp(0.10 + 0.12 * avg_space, 0.10, 0.28), 6),
            "wet_mix": round(clamp(0.38 + 0.28 * avg_space, 0.48, 0.70), 6),
            "master_gain": round(0.72 + min(0.08, (target_space - 7) * 0.005), 6),
        },
    )
    events.sort(
        key=lambda event: (
            event["start_s"],
            INSTRUMENT_ORDER[event["instrument"]],
            event["stable_index"],
        )
    )
    return events
