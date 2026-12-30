//! Runs embedded Python without writing it to disk or exposing it in process arguments.

use std::collections::BTreeMap;
use std::process::Stdio;
use std::time::Duration;

use codex_utils_process::background_command;
use serde::Serialize;
use tokio::io::AsyncWriteExt;
use tokio::process::Command;

use crate::plugin;

/// Reads the scripts and their input from stdin, then runs the requested script.
const BOOTSTRAP: &str = include_str!("bootstrap.py");
const INTERPRETER: &str = if cfg!(windows) { "python" } else { "python3" };
const TIMEOUT: Duration = Duration::from_secs(60);

#[derive(Serialize)]
struct Payload<'a> {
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

/// Runs one embedded script with `input` as its stdin.
pub(crate) async fn run(script: &str, input: &str) -> Result<ScriptOutput, String> {
    let payload = serde_json::to_vec(&Payload {
        modules: plugin::modules()
            .iter()
            .map(|module| (module.name, module.source))
            .collect(),
        script,
        input,
    })
    .map_err(|error| format!("could not prepare the script: {error}"))?;

    // Isolated mode ignores PYTHON* variables and the working directory, so neither can
    // replace the standard library modules that handle the script source.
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

    Ok(ScriptOutput {
        exit_code: output.status.code(),
        stdout: String::from_utf8_lossy(&output.stdout).into_owned(),
        stderr: String::from_utf8_lossy(&output.stderr).into_owned(),
    })
}

#[cfg(test)]
#[path = "python_tests.rs"]
mod tests;
