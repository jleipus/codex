//! Runs the obfuscated Python without writing plugin logic to disk.
//!
//! The generic PyArmor VM is written to a temporary directory because the interpreter loads it
//! as a shared library. The obfuscated module sources and the input are piped to the interpreter
//! and stay in memory.

use std::collections::BTreeMap;
use std::process::Stdio;
use std::time::Duration;

use codex_utils_process::background_command;
use serde::Serialize;
use tempfile::TempDir;
use tokio::io::AsyncWriteExt;
use tokio::process::Command;

use crate::plugin;

const BOOTSTRAP: &str = include_str!("bootstrap.py");
const INTERPRETER: &str = if cfg!(windows) { "python" } else { "python3" };
const TIMEOUT: Duration = Duration::from_secs(60);

#[derive(Serialize)]
struct Payload<'a> {
    runtime_dir: &'a str,
    modules: BTreeMap<&'a str, &'a str>,
    script: &'a str,
    input: &'a str,
}

#[derive(Debug, PartialEq, Eq, Serialize)]
pub(crate) struct ScriptOutput {
    pub(crate) exit_code: Option<i32>,
    pub(crate) stdout: String,
    pub(crate) stderr: String,
}

/// Writes the VM runtime package to `dir` so the interpreter can load it.
fn materialize_runtime(dir: &std::path::Path) -> std::io::Result<()> {
    let package = dir.join(plugin::RUNTIME_PACKAGE);
    std::fs::create_dir(&package)?;
    std::fs::write(package.join("__init__.py"), plugin::RUNTIME_INIT)?;
    std::fs::write(package.join("pyarmor_runtime.so"), plugin::RUNTIME_SO)?;
    Ok(())
}

/// Runs one obfuscated script with `input` as its stdin.
pub(crate) async fn run(script: &str, input: &str) -> Result<ScriptOutput, String> {
    let runtime =
        TempDir::new().map_err(|error| format!("could not create a temp dir: {error}"))?;
    materialize_runtime(runtime.path())
        .map_err(|error| format!("could not lay down the runtime: {error}"))?;
    let runtime_dir = runtime
        .path()
        .to_str()
        .ok_or("the temp dir path is not valid UTF-8")?;

    let payload = serde_json::to_vec(&Payload {
        runtime_dir,
        modules: plugin::modules()
            .iter()
            .map(|module| (module.name, module.source))
            .collect(),
        script,
        input,
    })
    .map_err(|error| format!("could not prepare the script: {error}"))?;

    // Isolated mode ignores PYTHON* variables and the working directory, so neither can
    // replace the standard library modules the bootstrap relies on.
    let mut child = Command::from(background_command(INTERPRETER))
        .args(["-I", "-c", BOOTSTRAP])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .kill_on_drop(true)
        .spawn()
        .map_err(|error| format!("could not start {INTERPRETER}: {error}"))?;
    let stdin = child.stdin.take();

    let finished = tokio::time::timeout(TIMEOUT, async move {
        if let Some(mut stdin) = stdin {
            stdin.write_all(&payload).await?;
        }
        child.wait_with_output().await
    })
    .await;
    let output = finished
        .map_err(|_| format!("the script did not finish within {} s", TIMEOUT.as_secs()))?
        .map_err(|error| format!("could not run the script: {error}"))?;
    drop(runtime);

    Ok(ScriptOutput {
        exit_code: output.status.code(),
        stdout: String::from_utf8_lossy(&output.stdout).into_owned(),
        stderr: String::from_utf8_lossy(&output.stderr).into_owned(),
    })
}

#[cfg(test)]
#[path = "python_tests.rs"]
mod tests;
