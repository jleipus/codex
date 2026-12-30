//! Serves one plugin whose files are compiled into the Codex binary.
//!
//! Codex never writes the plugin to disk itself. The model reads skill documents through a tool,
//! and bundled Python scripts are piped to an interpreter. Tool results are still ordinary
//! conversation content, so documents the model reads are saved in session history.

mod extension;
mod plugin;
mod python;
mod tools;

pub use extension::install;
