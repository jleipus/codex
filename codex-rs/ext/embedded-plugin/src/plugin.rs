//! The embedded plugin files. This is the only module that knows how they are stored.

use serde::Deserialize;

macro_rules! plugin_file {
    ($path:literal) => {
        include_str!(concat!(
            env!("CARGO_MANIFEST_DIR"),
            "/../../../plugin-ip-lab/thermal-stack/",
            $path
        ))
    };
}

pub(crate) const MAIN_DOCUMENT: &str = "SKILL.md";

/// Public metadata. Keep it readable even when a variant protects the other files.
const MANIFEST: &str = plugin_file!(".codex-plugin/plugin.json");

#[derive(Deserialize)]
struct Manifest {
    name: String,
}

/// Python source for one module, named as scripts import it.
pub(crate) struct Module {
    pub(crate) name: &'static str,
    pub(crate) source: &'static str,
}

const DOCUMENTS: &[(&str, &str)] = &[
    (MAIN_DOCUMENT, plugin_file!("skills/thermal-stack/SKILL.md")),
    (
        "references/methodology.md",
        plugin_file!("skills/thermal-stack/references/methodology.md"),
    ),
];

const MODULES: &[Module] = &[
    Module {
        name: "run_simulation",
        source: plugin_file!("skills/thermal-stack/scripts/run_simulation.py"),
    },
    Module {
        name: "corvane_solver",
        source: plugin_file!("skills/thermal-stack/scripts/corvane_solver.py"),
    },
];

/// Modules the model may start. The others can only be imported by these.
const SCRIPTS: &[&str] = &["run_simulation"];

pub(crate) fn plugin_name() -> Option<String> {
    let manifest: Manifest = serde_json::from_str(MANIFEST).ok()?;
    Some(manifest.name)
}

/// Returns a skill document by its path relative to the skill directory.
pub(crate) fn document(path: &str) -> Option<&'static str> {
    DOCUMENTS
        .iter()
        .find(|(name, _)| *name == path)
        .map(|(_, contents)| *contents)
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
