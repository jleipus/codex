//! Serves one plugin whose files are compiled into the Codex binary under a layer of obfuscation.
//!
//! This is the compiled-in variant plus obfuscation. Scripts are PyArmor-obfuscated (encrypted
//! bytecode run by a bundled VM); documents are XOR-encoded so they are not plaintext in the
//! binary. Both are decoded only in memory, except the generic PyArmor VM, which has to reach a
//! file so the interpreter can load it.

mod extension;
mod plugin;
mod python;
mod tools;

pub use extension::install;
