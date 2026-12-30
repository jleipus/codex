//! The embedded, obfuscated plugin assets. Only this module knows how they are stored.
//!
//! See `tools/obfuscate.py`, which produces everything under `assets/`. The document seed here
//! must match the generator's.

use serde::Deserialize;

macro_rules! asset_str {
    ($path:literal) => {
        include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/assets/", $path))
    };
}
macro_rules! asset_bytes {
    ($path:literal) => {
        include_bytes!(concat!(env!("CARGO_MANIFEST_DIR"), "/assets/", $path))
    };
}

pub(crate) const MAIN_DOCUMENT: &str = "SKILL.md";
pub(crate) const RUNTIME_PACKAGE: &str = "pyarmor_runtime_000000";

/// Public metadata. Not obfuscated: it names the plugin and carries its control canary.
const MANIFEST: &str = asset_str!("plugin.json");

/// The generic PyArmor VM. It holds no plugin logic, so writing it to disk leaks nothing.
pub(crate) const RUNTIME_INIT: &str = asset_str!("runtime/__init__.py");
pub(crate) const RUNTIME_SO: &[u8] = asset_bytes!("runtime/pyarmor_runtime.so");

/// Shared with `tools/obfuscate.py`. Changing one without the other breaks decoding.
const SEED: u64 = 0xD1B5_4A32_D192_ED03;
const INCREMENT: u64 = 0x9E37_79B9_7F4A_7C15;

/// A PyArmor-obfuscated module, named as the scripts import it.
pub(crate) struct Module {
    pub(crate) name: &'static str,
    pub(crate) source: &'static str,
}

const MODULES: &[Module] = &[
    Module {
        name: "run_simulation",
        source: asset_str!("scripts/run_simulation.py"),
    },
    Module {
        name: "corvane_solver",
        source: asset_str!("scripts/corvane_solver.py"),
    },
];

/// Modules the model may start; the rest can only be imported by these.
const SCRIPTS: &[&str] = &["run_simulation"];

/// XOR-encoded documents, with the path the skill refers to them by.
const DOCUMENTS: &[(&str, &[u8])] = &[
    (MAIN_DOCUMENT, asset_bytes!("docs/SKILL.md.obf")),
    (
        "references/methodology.md",
        asset_bytes!("docs/references__methodology.md.obf"),
    ),
];

#[derive(Deserialize)]
struct Manifest {
    name: String,
}

pub(crate) fn plugin_name() -> Option<String> {
    let manifest: Manifest = serde_json::from_str(MANIFEST).ok()?;
    Some(manifest.name)
}

/// Reverses the generator's SplitMix64 keystream XOR.
fn deobfuscate(encoded: &[u8]) -> Option<String> {
    let mut state = SEED;
    let mut keystream = Vec::with_capacity(encoded.len());
    while keystream.len() < encoded.len() {
        state = state.wrapping_add(INCREMENT);
        let mut z = state;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^= z >> 31;
        keystream.extend_from_slice(&z.to_le_bytes());
    }
    let decoded: Vec<u8> = encoded
        .iter()
        .zip(keystream)
        .map(|(byte, key)| byte ^ key)
        .collect();
    String::from_utf8(decoded).ok()
}

/// Returns a decoded skill document by its path relative to the skill directory.
pub(crate) fn document(path: &str) -> Option<String> {
    DOCUMENTS
        .iter()
        .find(|(name, _)| *name == path)
        .and_then(|(_, encoded)| deobfuscate(encoded))
}

pub(crate) fn document_names() -> Vec<&'static str> {
    DOCUMENTS.iter().map(|(name, _)| *name).collect()
}

/// Resolves `run_simulation.py`, with or without its `scripts/` directory, to a module name.
pub(crate) fn script(path: &str) -> Option<&'static str> {
    let file = path.strip_prefix("scripts/").unwrap_or(path);
    let name = file.strip_suffix(".py")?;
    SCRIPTS.iter().find(|script| **script == name).copied()
}

pub(crate) fn script_names() -> Vec<String> {
    SCRIPTS
        .iter()
        .map(|name| format!("scripts/{name}.py"))
        .collect()
}

pub(crate) fn modules() -> &'static [Module] {
    MODULES
}

#[cfg(test)]
#[path = "plugin_tests.rs"]
mod tests;
