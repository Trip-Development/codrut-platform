"""Paza principală a plicului 244: fără obiectiv, instrucțiunile sunt octet cu octet cele de azi.

Amprentele de mai jos (`AMPRENTE`) au fost calculate pe baza `9d3ea9c` (vârful plicului 240),
ÎNAINTE de orice schimbare (pasul A0, `.audit/cody-plic244/raw/A0-amprente-azi.txt`), cu
generatorul `_cazurile` din acest fișier. Chemarea fără argumentul nou și chemarea cu
`obiectiv=None` trebuie să dea exact aceleași șiruri.

Plicul 249 a schimbat NUMAI amprentele ieșirilor care conțin `actor.md` (90 din 219 și cele 8
cereri de actor pe serviciu; `.audit/cody-plic249/raw/A0-amprente.txt`): propoziția aprobată de
Andrei [esti-ai-fara-glume], la finalul lui `actor.md`.

Plicul 277 a schimbat NUMAI amprentele ieșirilor care conțin `actor.md` sau numele personajului
(99 din 219 și cererile de actor pe serviciu; `.audit/cody-plic277/raw/A1-amprente.txt`):
paragraful aprobat de Andrei [277-text-nume] și lista lui de prenume.

Pe serviciu: o sesiune pornită fără `pe_obiectiv` (salut → „Da, hai.” → 2 replici, pe ambele
drumuri) nu trimite nimic din textele obiectivului, iar competența țintă (plicul 165) se
calculează ca azi.
"""

from __future__ import annotations

import hashlib
import os
import re

import pytest

BIBLIOTECA = os.environ.get("BIBLIOTECA_PATH", "")

PROFILURI = {
    "gol": None,
    "conduce": {"conduce_oameni": True, "nr_roleplay_anterioare": 1, "nr_sesiuni_anterioare": 2},
    "nu_conduce": {
        "conduce_oameni": False, "nr_roleplay_anterioare": 2, "nr_sesiuni_anterioare": 1,
    },
}
MEMORII = {
    "fara": None,
    "cu": [{
        "created_at": "2026-11-01T10:00:00",
        "relevance_score": 90,
        "relevant_competencies": ["Ascultare activă"],
        "personal_context": {"role": "coordonator", "team_size": "6"},
        "evolution_signals": {"progress": "pune întrebări înainte să răspundă"},
    }],
}
COMPETENTE_TINTA = {"fara": None, "ascultare": "Ascultare activă"}


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _cazurile(**extra) -> list[tuple[str, str]]:
    """Toate ieșirile măsurate la A0. `extra` (de ex. `obiectiv=None`) merge numai la cele trei
    funcții care primesc parametrul nou."""
    from codrut.modules.practice.prompts import (
        bloc_de_distributie,
        get_prompts_pe_meserii,
        get_system_prompt_for_kind,
        regula_setupului_la_doua_apeluri,
    )

    out: list[tuple[str, str]] = []
    for kind in ("roleplay", "knowledge", "coaching"):
        for hl in range(5):
            for mem_k, mem in MEMORII.items():
                for prof_k, prof in PROFILURI.items():
                    text = get_system_prompt_for_kind(
                        kind,
                        name="Fox 34",
                        history_length=hl,
                        quiz_competency="mix" if kind == "knowledge" else None,
                        project_competencies=["Ascultare activă", "Feedback asertiv"],
                        memories=mem,
                        biblioteca_path=BIBLIOTECA,
                        profil_rol=prof,
                        **extra,
                    )
                    out.append((f"sys|{kind}|{hl}|{mem_k}|{prof_k}", text))
    for hl in range(5):
        for mem_k, mem in MEMORII.items():
            for tinta_k, tinta in COMPETENTE_TINTA.items():
                for prof_k, prof in PROFILURI.items():
                    actor, profesor = get_prompts_pe_meserii(
                        name="Fox 34",
                        history_length=hl,
                        memories=mem,
                        biblioteca_path=BIBLIOTECA,
                        profil_rol=prof,
                        competenta_tinta=tinta,
                        **extra,
                    )
                    cheie = f"{hl}|{mem_k}|{tinta_k}|{prof_k}"
                    out.append((f"actor|{cheie}", actor))
                    out.append((f"profesor|{cheie}", profesor))
    for prof_k, prof in PROFILURI.items():
        out.append((f"distributie|{prof_k}", bloc_de_distributie(prof, "Ion")))
        for tinta_k, tinta in COMPETENTE_TINTA.items():
            out.append((
                f"setup|{prof_k}|{tinta_k}",
                regula_setupului_la_doua_apeluri(prof, "Fox 34", tinta),
            ))
    return out


# --- A0, baza 9d3ea9c (lipite din raw/A0-amprente-azi.txt) ---
AMPRENTE: dict[str, str] = {
    "sys|roleplay|0|fara|gol":
        "ef3a6711e70b9fa592eebb4e27b2e27e48d422802fed5f0e1e096d67e185d46b",
    "sys|roleplay|0|fara|conduce":
        "ef3a6711e70b9fa592eebb4e27b2e27e48d422802fed5f0e1e096d67e185d46b",
    "sys|roleplay|0|fara|nu_conduce":
        "ef3a6711e70b9fa592eebb4e27b2e27e48d422802fed5f0e1e096d67e185d46b",
    "sys|roleplay|0|cu|gol":
        "e95b25c7e7d6ecd9e488877376d340533414594d8a5ddcd7ea5c43b2b4008e82",
    "sys|roleplay|0|cu|conduce":
        "e95b25c7e7d6ecd9e488877376d340533414594d8a5ddcd7ea5c43b2b4008e82",
    "sys|roleplay|0|cu|nu_conduce":
        "e95b25c7e7d6ecd9e488877376d340533414594d8a5ddcd7ea5c43b2b4008e82",
    "sys|roleplay|1|fara|gol":
        "ef3a6711e70b9fa592eebb4e27b2e27e48d422802fed5f0e1e096d67e185d46b",
    "sys|roleplay|1|fara|conduce":
        "ef3a6711e70b9fa592eebb4e27b2e27e48d422802fed5f0e1e096d67e185d46b",
    "sys|roleplay|1|fara|nu_conduce":
        "ef3a6711e70b9fa592eebb4e27b2e27e48d422802fed5f0e1e096d67e185d46b",
    "sys|roleplay|1|cu|gol":
        "e95b25c7e7d6ecd9e488877376d340533414594d8a5ddcd7ea5c43b2b4008e82",
    "sys|roleplay|1|cu|conduce":
        "e95b25c7e7d6ecd9e488877376d340533414594d8a5ddcd7ea5c43b2b4008e82",
    "sys|roleplay|1|cu|nu_conduce":
        "e95b25c7e7d6ecd9e488877376d340533414594d8a5ddcd7ea5c43b2b4008e82",
    "sys|roleplay|2|fara|gol":
        "30bbc4bcf4cc87e80cbad1642d9b46bbdd873585ca58f2ef45558abb76bca309",
    "sys|roleplay|2|fara|conduce":
        "bbaa11b6b6add04cb4f576d10e8af26633ae6c6ec9326d270526609d4bc5827d",
    "sys|roleplay|2|fara|nu_conduce":
        "c4fb002c172e453f8b0095c3e9b675d3169b4a409b725cc50ea7db95fc728999",
    "sys|roleplay|2|cu|gol":
        "4e448e76c4399d9ab8c7356647613c6947b84444b95ce8f2aed4d64e95dc0786",
    "sys|roleplay|2|cu|conduce":
        "6e47e83fdb29539a5a79f8051a0d70119cae2392606638a77a594dbb3a94e7e0",
    "sys|roleplay|2|cu|nu_conduce":
        "5711384502f3d836fa5e830aaedea0ac053efd97ca862c9daf49339c6b2e31db",
    "sys|roleplay|3|fara|gol":
        "00b458080f37e2933a6a9e886ab61bb40ffba0ffba56e6bfffc13b6e1559c50b",
    "sys|roleplay|3|fara|conduce":
        "00b458080f37e2933a6a9e886ab61bb40ffba0ffba56e6bfffc13b6e1559c50b",
    "sys|roleplay|3|fara|nu_conduce":
        "00b458080f37e2933a6a9e886ab61bb40ffba0ffba56e6bfffc13b6e1559c50b",
    "sys|roleplay|3|cu|gol":
        "00b458080f37e2933a6a9e886ab61bb40ffba0ffba56e6bfffc13b6e1559c50b",
    "sys|roleplay|3|cu|conduce":
        "00b458080f37e2933a6a9e886ab61bb40ffba0ffba56e6bfffc13b6e1559c50b",
    "sys|roleplay|3|cu|nu_conduce":
        "00b458080f37e2933a6a9e886ab61bb40ffba0ffba56e6bfffc13b6e1559c50b",
    "sys|roleplay|4|fara|gol":
        "00b458080f37e2933a6a9e886ab61bb40ffba0ffba56e6bfffc13b6e1559c50b",
    "sys|roleplay|4|fara|conduce":
        "00b458080f37e2933a6a9e886ab61bb40ffba0ffba56e6bfffc13b6e1559c50b",
    "sys|roleplay|4|fara|nu_conduce":
        "00b458080f37e2933a6a9e886ab61bb40ffba0ffba56e6bfffc13b6e1559c50b",
    "sys|roleplay|4|cu|gol":
        "00b458080f37e2933a6a9e886ab61bb40ffba0ffba56e6bfffc13b6e1559c50b",
    "sys|roleplay|4|cu|conduce":
        "00b458080f37e2933a6a9e886ab61bb40ffba0ffba56e6bfffc13b6e1559c50b",
    "sys|roleplay|4|cu|nu_conduce":
        "00b458080f37e2933a6a9e886ab61bb40ffba0ffba56e6bfffc13b6e1559c50b",
    "sys|knowledge|0|fara|gol":
        "e2a6e10b9915e1287c7682220c15d805fb433aa54c1ffcb2d7317f8847163b55",
    "sys|knowledge|0|fara|conduce":
        "e2a6e10b9915e1287c7682220c15d805fb433aa54c1ffcb2d7317f8847163b55",
    "sys|knowledge|0|fara|nu_conduce":
        "e2a6e10b9915e1287c7682220c15d805fb433aa54c1ffcb2d7317f8847163b55",
    "sys|knowledge|0|cu|gol":
        "352de6a2743bd9241a1c5dff3404ffdbf624ad942c984c4e82f8ce142d463aa9",
    "sys|knowledge|0|cu|conduce":
        "352de6a2743bd9241a1c5dff3404ffdbf624ad942c984c4e82f8ce142d463aa9",
    "sys|knowledge|0|cu|nu_conduce":
        "352de6a2743bd9241a1c5dff3404ffdbf624ad942c984c4e82f8ce142d463aa9",
    "sys|knowledge|1|fara|gol":
        "e2a6e10b9915e1287c7682220c15d805fb433aa54c1ffcb2d7317f8847163b55",
    "sys|knowledge|1|fara|conduce":
        "e2a6e10b9915e1287c7682220c15d805fb433aa54c1ffcb2d7317f8847163b55",
    "sys|knowledge|1|fara|nu_conduce":
        "e2a6e10b9915e1287c7682220c15d805fb433aa54c1ffcb2d7317f8847163b55",
    "sys|knowledge|1|cu|gol":
        "352de6a2743bd9241a1c5dff3404ffdbf624ad942c984c4e82f8ce142d463aa9",
    "sys|knowledge|1|cu|conduce":
        "352de6a2743bd9241a1c5dff3404ffdbf624ad942c984c4e82f8ce142d463aa9",
    "sys|knowledge|1|cu|nu_conduce":
        "352de6a2743bd9241a1c5dff3404ffdbf624ad942c984c4e82f8ce142d463aa9",
    "sys|knowledge|2|fara|gol":
        "d059a620d832c3560140c2623c33af5e12543fa6408a81e179c66d48b0a1abe5",
    "sys|knowledge|2|fara|conduce":
        "d059a620d832c3560140c2623c33af5e12543fa6408a81e179c66d48b0a1abe5",
    "sys|knowledge|2|fara|nu_conduce":
        "d059a620d832c3560140c2623c33af5e12543fa6408a81e179c66d48b0a1abe5",
    "sys|knowledge|2|cu|gol":
        "1dc5cf4ea322238535720713c555f85cf109ff4cf46cccc1b2de0bf549385ff6",
    "sys|knowledge|2|cu|conduce":
        "1dc5cf4ea322238535720713c555f85cf109ff4cf46cccc1b2de0bf549385ff6",
    "sys|knowledge|2|cu|nu_conduce":
        "1dc5cf4ea322238535720713c555f85cf109ff4cf46cccc1b2de0bf549385ff6",
    "sys|knowledge|3|fara|gol":
        "b395874562fb70c8fd835efadbbbe656e65a5fa397a5b6009c89c58732cfd0b9",
    "sys|knowledge|3|fara|conduce":
        "b395874562fb70c8fd835efadbbbe656e65a5fa397a5b6009c89c58732cfd0b9",
    "sys|knowledge|3|fara|nu_conduce":
        "b395874562fb70c8fd835efadbbbe656e65a5fa397a5b6009c89c58732cfd0b9",
    "sys|knowledge|3|cu|gol":
        "b395874562fb70c8fd835efadbbbe656e65a5fa397a5b6009c89c58732cfd0b9",
    "sys|knowledge|3|cu|conduce":
        "b395874562fb70c8fd835efadbbbe656e65a5fa397a5b6009c89c58732cfd0b9",
    "sys|knowledge|3|cu|nu_conduce":
        "b395874562fb70c8fd835efadbbbe656e65a5fa397a5b6009c89c58732cfd0b9",
    "sys|knowledge|4|fara|gol":
        "b395874562fb70c8fd835efadbbbe656e65a5fa397a5b6009c89c58732cfd0b9",
    "sys|knowledge|4|fara|conduce":
        "b395874562fb70c8fd835efadbbbe656e65a5fa397a5b6009c89c58732cfd0b9",
    "sys|knowledge|4|fara|nu_conduce":
        "b395874562fb70c8fd835efadbbbe656e65a5fa397a5b6009c89c58732cfd0b9",
    "sys|knowledge|4|cu|gol":
        "b395874562fb70c8fd835efadbbbe656e65a5fa397a5b6009c89c58732cfd0b9",
    "sys|knowledge|4|cu|conduce":
        "b395874562fb70c8fd835efadbbbe656e65a5fa397a5b6009c89c58732cfd0b9",
    "sys|knowledge|4|cu|nu_conduce":
        "b395874562fb70c8fd835efadbbbe656e65a5fa397a5b6009c89c58732cfd0b9",
    "sys|coaching|0|fara|gol":
        "374f602adb7a0c0b9f680f5e1c2727776b7f61420ecfcd99e10d30835bb88941",
    "sys|coaching|0|fara|conduce":
        "2d673b8336b6093016c1fd0c368557ff282a87fc26002f7bf3c4be6ff5e00d07",
    "sys|coaching|0|fara|nu_conduce":
        "81759d3dc1823ab2440782db695c2ca8f79a2988b6852099d6cd2662c55bcaa3",
    "sys|coaching|0|cu|gol":
        "85f1f4155d748220c54cb625b24aa28e76a1df0cb9f2817614c4423166c3b0f2",
    "sys|coaching|0|cu|conduce":
        "224a703b7a9050910ec8e4ff422d850f5e2c26819c2bfbc295c43be8bc4e7305",
    "sys|coaching|0|cu|nu_conduce":
        "7460ae75b253af8ada41e26e6b586fd24ed25684cd50840b066f0258488030a3",
    "sys|coaching|1|fara|gol":
        "374f602adb7a0c0b9f680f5e1c2727776b7f61420ecfcd99e10d30835bb88941",
    "sys|coaching|1|fara|conduce":
        "2d673b8336b6093016c1fd0c368557ff282a87fc26002f7bf3c4be6ff5e00d07",
    "sys|coaching|1|fara|nu_conduce":
        "81759d3dc1823ab2440782db695c2ca8f79a2988b6852099d6cd2662c55bcaa3",
    "sys|coaching|1|cu|gol":
        "85f1f4155d748220c54cb625b24aa28e76a1df0cb9f2817614c4423166c3b0f2",
    "sys|coaching|1|cu|conduce":
        "224a703b7a9050910ec8e4ff422d850f5e2c26819c2bfbc295c43be8bc4e7305",
    "sys|coaching|1|cu|nu_conduce":
        "7460ae75b253af8ada41e26e6b586fd24ed25684cd50840b066f0258488030a3",
    "sys|coaching|2|fara|gol":
        "9df266d4d0148f2d22055a3ccf5e6a51874357fe19b01f32c7ee1e5a9f6026c1",
    "sys|coaching|2|fara|conduce":
        "9df266d4d0148f2d22055a3ccf5e6a51874357fe19b01f32c7ee1e5a9f6026c1",
    "sys|coaching|2|fara|nu_conduce":
        "9df266d4d0148f2d22055a3ccf5e6a51874357fe19b01f32c7ee1e5a9f6026c1",
    "sys|coaching|2|cu|gol":
        "67da9e32331eaa85953b9e942f4a20e17443e6fd258ef2c9678fdb403c7fd894",
    "sys|coaching|2|cu|conduce":
        "67da9e32331eaa85953b9e942f4a20e17443e6fd258ef2c9678fdb403c7fd894",
    "sys|coaching|2|cu|nu_conduce":
        "67da9e32331eaa85953b9e942f4a20e17443e6fd258ef2c9678fdb403c7fd894",
    "sys|coaching|3|fara|gol":
        "9df266d4d0148f2d22055a3ccf5e6a51874357fe19b01f32c7ee1e5a9f6026c1",
    "sys|coaching|3|fara|conduce":
        "9df266d4d0148f2d22055a3ccf5e6a51874357fe19b01f32c7ee1e5a9f6026c1",
    "sys|coaching|3|fara|nu_conduce":
        "9df266d4d0148f2d22055a3ccf5e6a51874357fe19b01f32c7ee1e5a9f6026c1",
    "sys|coaching|3|cu|gol":
        "9df266d4d0148f2d22055a3ccf5e6a51874357fe19b01f32c7ee1e5a9f6026c1",
    "sys|coaching|3|cu|conduce":
        "9df266d4d0148f2d22055a3ccf5e6a51874357fe19b01f32c7ee1e5a9f6026c1",
    "sys|coaching|3|cu|nu_conduce":
        "9df266d4d0148f2d22055a3ccf5e6a51874357fe19b01f32c7ee1e5a9f6026c1",
    "sys|coaching|4|fara|gol":
        "9df266d4d0148f2d22055a3ccf5e6a51874357fe19b01f32c7ee1e5a9f6026c1",
    "sys|coaching|4|fara|conduce":
        "9df266d4d0148f2d22055a3ccf5e6a51874357fe19b01f32c7ee1e5a9f6026c1",
    "sys|coaching|4|fara|nu_conduce":
        "9df266d4d0148f2d22055a3ccf5e6a51874357fe19b01f32c7ee1e5a9f6026c1",
    "sys|coaching|4|cu|gol":
        "9df266d4d0148f2d22055a3ccf5e6a51874357fe19b01f32c7ee1e5a9f6026c1",
    "sys|coaching|4|cu|conduce":
        "9df266d4d0148f2d22055a3ccf5e6a51874357fe19b01f32c7ee1e5a9f6026c1",
    "sys|coaching|4|cu|nu_conduce":
        "9df266d4d0148f2d22055a3ccf5e6a51874357fe19b01f32c7ee1e5a9f6026c1",
    "actor|0|fara|fara|gol":
        "be57609e30e51b5ea3ecc96241b027b63297005c47f49bb4ec25272942e68dd0",
    "profesor|0|fara|fara|gol":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|0|fara|fara|conduce":
        "be57609e30e51b5ea3ecc96241b027b63297005c47f49bb4ec25272942e68dd0",
    "profesor|0|fara|fara|conduce":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|0|fara|fara|nu_conduce":
        "be57609e30e51b5ea3ecc96241b027b63297005c47f49bb4ec25272942e68dd0",
    "profesor|0|fara|fara|nu_conduce":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|0|fara|ascultare|gol":
        "be57609e30e51b5ea3ecc96241b027b63297005c47f49bb4ec25272942e68dd0",
    "profesor|0|fara|ascultare|gol":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|0|fara|ascultare|conduce":
        "be57609e30e51b5ea3ecc96241b027b63297005c47f49bb4ec25272942e68dd0",
    "profesor|0|fara|ascultare|conduce":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|0|fara|ascultare|nu_conduce":
        "be57609e30e51b5ea3ecc96241b027b63297005c47f49bb4ec25272942e68dd0",
    "profesor|0|fara|ascultare|nu_conduce":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|0|cu|fara|gol":
        "d590046faa064baaf06ec36282bc56b4fa7defd8472430bff4c53921b36f8fa6",
    "profesor|0|cu|fara|gol":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|0|cu|fara|conduce":
        "d590046faa064baaf06ec36282bc56b4fa7defd8472430bff4c53921b36f8fa6",
    "profesor|0|cu|fara|conduce":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|0|cu|fara|nu_conduce":
        "d590046faa064baaf06ec36282bc56b4fa7defd8472430bff4c53921b36f8fa6",
    "profesor|0|cu|fara|nu_conduce":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|0|cu|ascultare|gol":
        "d590046faa064baaf06ec36282bc56b4fa7defd8472430bff4c53921b36f8fa6",
    "profesor|0|cu|ascultare|gol":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|0|cu|ascultare|conduce":
        "d590046faa064baaf06ec36282bc56b4fa7defd8472430bff4c53921b36f8fa6",
    "profesor|0|cu|ascultare|conduce":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|0|cu|ascultare|nu_conduce":
        "d590046faa064baaf06ec36282bc56b4fa7defd8472430bff4c53921b36f8fa6",
    "profesor|0|cu|ascultare|nu_conduce":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|1|fara|fara|gol":
        "be57609e30e51b5ea3ecc96241b027b63297005c47f49bb4ec25272942e68dd0",
    "profesor|1|fara|fara|gol":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|1|fara|fara|conduce":
        "be57609e30e51b5ea3ecc96241b027b63297005c47f49bb4ec25272942e68dd0",
    "profesor|1|fara|fara|conduce":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|1|fara|fara|nu_conduce":
        "be57609e30e51b5ea3ecc96241b027b63297005c47f49bb4ec25272942e68dd0",
    "profesor|1|fara|fara|nu_conduce":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|1|fara|ascultare|gol":
        "be57609e30e51b5ea3ecc96241b027b63297005c47f49bb4ec25272942e68dd0",
    "profesor|1|fara|ascultare|gol":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|1|fara|ascultare|conduce":
        "be57609e30e51b5ea3ecc96241b027b63297005c47f49bb4ec25272942e68dd0",
    "profesor|1|fara|ascultare|conduce":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|1|fara|ascultare|nu_conduce":
        "be57609e30e51b5ea3ecc96241b027b63297005c47f49bb4ec25272942e68dd0",
    "profesor|1|fara|ascultare|nu_conduce":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|1|cu|fara|gol":
        "d590046faa064baaf06ec36282bc56b4fa7defd8472430bff4c53921b36f8fa6",
    "profesor|1|cu|fara|gol":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|1|cu|fara|conduce":
        "d590046faa064baaf06ec36282bc56b4fa7defd8472430bff4c53921b36f8fa6",
    "profesor|1|cu|fara|conduce":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|1|cu|fara|nu_conduce":
        "d590046faa064baaf06ec36282bc56b4fa7defd8472430bff4c53921b36f8fa6",
    "profesor|1|cu|fara|nu_conduce":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|1|cu|ascultare|gol":
        "d590046faa064baaf06ec36282bc56b4fa7defd8472430bff4c53921b36f8fa6",
    "profesor|1|cu|ascultare|gol":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|1|cu|ascultare|conduce":
        "d590046faa064baaf06ec36282bc56b4fa7defd8472430bff4c53921b36f8fa6",
    "profesor|1|cu|ascultare|conduce":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|1|cu|ascultare|nu_conduce":
        "d590046faa064baaf06ec36282bc56b4fa7defd8472430bff4c53921b36f8fa6",
    "profesor|1|cu|ascultare|nu_conduce":
        "3d36203e6d7261c7e0333d8e369bddd0b5105efc03881c81642d38afd00d5481",
    "actor|2|fara|fara|gol":
        "ba9f9c7a666e4a2e13a4ea4921471c44adfc324d5fa155167a1ce05c56927c18",
    "profesor|2|fara|fara|gol":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|2|fara|fara|conduce":
        "0a09a4bdf6912f7d088fb2649db351f770cb62a34fd8bc1c0c73a635c224ee02",
    "profesor|2|fara|fara|conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|2|fara|fara|nu_conduce":
        "29a0ce85eff4be2ec6cdc7bd781f67ee6caa7f64e70921cce0b80eadae8f3302",
    "profesor|2|fara|fara|nu_conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|2|fara|ascultare|gol":
        "a4acafbb506a8919881a89f98f1694d57ea76f63efc30b9759f9aacc96aa652b",
    "profesor|2|fara|ascultare|gol":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|2|fara|ascultare|conduce":
        "85bba0c1633ba1f92ff152c661d4fa297ffac953a78ed60ee2cb3cd7cd29d630",
    "profesor|2|fara|ascultare|conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|2|fara|ascultare|nu_conduce":
        "15d37fc3334c87d075618e22e6dcd4586ee9979eb2808e0a510e28bd8b28aaec",
    "profesor|2|fara|ascultare|nu_conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|2|cu|fara|gol":
        "8df0e93e788e1fcd07a860f718ed1739839485499d1081ea8a37ba0857327f45",
    "profesor|2|cu|fara|gol":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|2|cu|fara|conduce":
        "e78924bf7fd4723007faf7a22d5e982f3621391f66d31274b4331bdabf6abb5a",
    "profesor|2|cu|fara|conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|2|cu|fara|nu_conduce":
        "db2d8d41830186599c80266166ccbc6748cba953daf84267b71974f7ead33cfa",
    "profesor|2|cu|fara|nu_conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|2|cu|ascultare|gol":
        "3723a85fb8345e8c080649cc0c574dfc471c5e13345ec43c64620da6c15be510",
    "profesor|2|cu|ascultare|gol":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|2|cu|ascultare|conduce":
        "60bc206e7c94b6572369d9801c3d67c75a9e2e5f7815d500edb593b316eca22c",
    "profesor|2|cu|ascultare|conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|2|cu|ascultare|nu_conduce":
        "983b441b6ab1a27459b5309c8eccabc4547ec769fab19c52e1f610b54fdd4d24",
    "profesor|2|cu|ascultare|nu_conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|3|fara|fara|gol":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|3|fara|fara|gol":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|3|fara|fara|conduce":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|3|fara|fara|conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|3|fara|fara|nu_conduce":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|3|fara|fara|nu_conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|3|fara|ascultare|gol":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|3|fara|ascultare|gol":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|3|fara|ascultare|conduce":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|3|fara|ascultare|conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|3|fara|ascultare|nu_conduce":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|3|fara|ascultare|nu_conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|3|cu|fara|gol":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|3|cu|fara|gol":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|3|cu|fara|conduce":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|3|cu|fara|conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|3|cu|fara|nu_conduce":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|3|cu|fara|nu_conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|3|cu|ascultare|gol":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|3|cu|ascultare|gol":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|3|cu|ascultare|conduce":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|3|cu|ascultare|conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|3|cu|ascultare|nu_conduce":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|3|cu|ascultare|nu_conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|4|fara|fara|gol":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|4|fara|fara|gol":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|4|fara|fara|conduce":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|4|fara|fara|conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|4|fara|fara|nu_conduce":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|4|fara|fara|nu_conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|4|fara|ascultare|gol":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|4|fara|ascultare|gol":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|4|fara|ascultare|conduce":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|4|fara|ascultare|conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|4|fara|ascultare|nu_conduce":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|4|fara|ascultare|nu_conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|4|cu|fara|gol":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|4|cu|fara|gol":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|4|cu|fara|conduce":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|4|cu|fara|conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|4|cu|fara|nu_conduce":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|4|cu|fara|nu_conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|4|cu|ascultare|gol":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|4|cu|ascultare|gol":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|4|cu|ascultare|conduce":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|4|cu|ascultare|conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "actor|4|cu|ascultare|nu_conduce":
        "82a2f5f7a2efae921819ba79b422e9c90e5e8f26510b2ee7dea41a046c1a60e7",
    "profesor|4|cu|ascultare|nu_conduce":
        "77eccd0a98208e27151008cfa3f4740817e85b8293abd3ce63925187f011fc62",
    "distributie|gol":
        "abab579a0721298009ffedd146b8ee5e29b8429bd57afd0423933bc14fa87ea2",
    "setup|gol|fara":
        "2a28782dff14814bbc353430d77ccd8f78e43412f2551df7961d40380ad18a34",
    "setup|gol|ascultare":
        "855c06453555f529addaf10c4b3a98ddd40daf39720d027521ae4ef5c5b7a26e",
    "distributie|conduce":
        "9eab7ad170d61f3a88243541b1b76919bcb572e70f4de332416e8eaf0d3189b1",
    "setup|conduce|fara":
        "a85e483d4ff4b0211cb06830493f01a2712d5f07a8d1b514b0c43c2bfcbfcd8b",
    "setup|conduce|ascultare":
        "c985113c1709cf86f1ec878eba3d30f55dd72b9a65c8a4979aaafa26b03441a0",
    "distributie|nu_conduce":
        "81a4f2b307e186268b623538194cd9e412346df9ae7f360dc7f423df2cf7e00b",
    "setup|nu_conduce|fara":
        "fea815a343d10088370f98209196fa010a5ccec0d0f4bfab2f6a82b065857b0c",
    "setup|nu_conduce|ascultare":
        "e8af1d269c405cc1f6f8d55274b0170ab90562cc98fac37f9304b236904f1dc8",
}


def test_amprentele_sunt_ale_tuturor_cazurilor() -> None:
    chei = [k for k, _ in _cazurile()]
    assert len(chei) == len(set(chei))
    assert set(chei) == set(AMPRENTE)


def test_fara_argumentul_nou_instructiunile_sunt_cele_de_azi() -> None:
    diferite = [k for k, text in _cazurile() if _sha(text) != AMPRENTE.get(k)]
    assert diferite == []


def test_cu_obiectiv_none_instructiunile_sunt_cele_de_azi() -> None:
    diferite = [k for k, text in _cazurile(obiectiv=None) if _sha(text) != AMPRENTE.get(k)]
    assert diferite == []


# A0 pe serviciu (corecția 7): instrucțiunile trimise efectiv, în ordine (salut, „Da, hai.”, două
# replici), cu codul omului înlocuit cu <COD> — codul se trage la întâmplare; fără el, două rulări
# dau aceleași amprente (măsurat la A0).
AMPRENTE_SERVICIU: dict[bool, list[str]] = {
    True: [
        "c890f18dea070bf7689aebd3be1b6f867933df10910150d810661b0f72c0f636",
        "f5822da0eef1fd06a95df07ed0f7183ce7b98d58ffc767dbbfa9c55232904d1c",
        "9fbb5ccd530220131e6d6993c0245b5f9403496aa22a4483f54040e609b5b19f",
        "a1467ea2c6c4d40bb9beb6220aae8251cd6bafee830cdc2f5a8152c96a456d80",
        "9fbb5ccd530220131e6d6993c0245b5f9403496aa22a4483f54040e609b5b19f",
        "a1467ea2c6c4d40bb9beb6220aae8251cd6bafee830cdc2f5a8152c96a456d80",
    ],
    False: [
        "c890f18dea070bf7689aebd3be1b6f867933df10910150d810661b0f72c0f636",
        "79e2ae1bf430444546fd9117afc5122b5a1217ce21d5d1c9d353f6c0952fa629",
        "5d7cece6a33f42eaab14a4c2b4b70605dad91fdffe82498d7c0abcf3a93e09f7",
        "5d7cece6a33f42eaab14a4c2b4b70605dad91fdffe82498d7c0abcf3a93e09f7",
    ],
}


_COD = re.compile(r"sub codul „([^”]+)”")


def _fara_cod(text: str | None) -> str:
    text = text or ""
    m = _COD.search(text)
    return text.replace(m.group(1), "<COD>") if m else text


SEMNE_OBIECTIV = ("OBIECTIVUL OMULUI", "AZI SCENA PORNEȘTE", "Semnul că a reușit")


async def _sesiune_obisnuita(doua_apeluri: bool):
    from redis.asyncio import Redis

    from codrut.core.config import Settings
    from codrut.core.database import SessionLocal
    from codrut.modules.practice.generation_provider import LocalGenerationProvider
    from codrut.modules.practice.models import PracticeSession, SessionKind
    from codrut.modules.practice.service import PracticeSessionService
    from test_competenta_tinta import _pregatire

    settings = Settings(generation_provider="local", practice_two_calls=doua_apeluri)
    furnizor = LocalGenerationProvider(settings)
    async with SessionLocal() as s:
        ctx = await _pregatire(
            s, {"Ascultare activă": 2, "Feedback asertiv": 0, "Limite sănătoase": 1}
        )
        redis = Redis.from_url(settings.redis_url, decode_responses=True)
        svc = PracticeSessionService(session=s, redis=redis, generation_provider=furnizor,
                                     settings=settings)
        sed, _ = await svc.start_session(principal=ctx["principal"], project_id=ctx["project"].id,
                                         kind=SessionKind.roleplay)
        n_salut = len(furnizor.recorded_requests)
        for text in ("Da, hai.", "Înțeleg ce spui. Ce anume te îngrijorează?",
                     "Hai să stabilim împreună un termen."):
            await svc.add_participant_turn(principal=ctx["principal"], session_id=sed.id,
                                           text=text)
        sesiunea = await s.get(PracticeSession, sed.id)
        objective_id = sesiunea.objective_id if hasattr(sesiunea, "objective_id") else None
        cereri = list(furnizor.recorded_requests)
        await s.rollback()
        await redis.aclose()
    return cereri, n_salut, objective_id


@pytest.mark.asyncio
@pytest.mark.parametrize("doua_apeluri", [True, False])
async def test_sesiunea_obisnuita_nu_primeste_nimic_din_obiectiv(doua_apeluri: bool) -> None:
    from codrut.contracts.generation import GenerationPurpose

    cereri, n_salut, objective_id = await _sesiune_obisnuita(doua_apeluri)
    assert objective_id is None
    assert n_salut == 1
    # instrucțiunile trimise efectiv sunt cele de azi, octet cu octet (în afară de cod)
    assert [_sha(_fara_cod(c.system_instruction)) for c in cereri] == (
        AMPRENTE_SERVICIU[doua_apeluri]
    )
    for c in cereri:
        for semn in SEMNE_OBIECTIV:
            assert semn not in (c.system_instruction or "")
    confirmarea = cereri[n_salut]
    assert confirmarea.purpose == GenerationPurpose.actor
    if doua_apeluri:
        # competența țintă se calculează ca azi (plicul 165), lângă regula setup-ului
        assert "mai ales competența „Feedback asertiv”" in confirmarea.system_instruction
        assert "DISTRIBUȚIA SCENEI" in confirmarea.system_instruction
        # replicile de joc: actor + profesor, în paralel
        assert [c.purpose for c in cereri[n_salut + 1:]] == [
            GenerationPurpose.actor, GenerationPurpose.evaluator,
        ] * 2
    else:
        assert "mai ales competența" not in confirmarea.system_instruction
        assert "DISTRIBUȚIA SCENEI" in confirmarea.system_instruction
        assert len(cereri) == n_salut + 3
