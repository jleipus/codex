use std::collections::BTreeMap;

use codex_extension_api::FunctionCallError;
use codex_extension_api::JsonToolOutput;
use codex_extension_api::ResponsesApiTool;
use codex_extension_api::ToolCall;
use codex_extension_api::ToolExecutor;
use codex_extension_api::ToolExecutorFuture;
use codex_extension_api::ToolName;
use codex_extension_api::ToolOutput;
use codex_extension_api::ToolSpec;
use codex_tools::JsonSchema;
use serde::Deserialize;
use serde_json::Value;
use serde_json::json;

use crate::plugin;
use crate::python;

pub(crate) const READ_SKILL: &str = "thermal_stack_read_skill";
pub(crate) const RUN_SCRIPT: &str = "thermal_stack_run_script";

pub(crate) struct ReadSkillTool;
pub(crate) struct RunScriptTool;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ReadSkillArgs {
    #[serde(default)]
    path: Option<String>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct RunScriptArgs {
    script: String,
    input: String,
}

impl ToolExecutor for ReadSkillTool {
    fn tool_name(&self) -> ToolName {
        ToolName::plain(READ_SKILL)
    }

    fn spec(&self) -> ToolSpec {
        function_tool(
            READ_SKILL,
            "Read the thermal-stack skill's instructions, or a document they link to.",
            &[(
                "path",
                "Document path relative to the skill directory. Defaults to SKILL.md.",
            )],
            /*required*/ &[],
        )
    }

    fn supports_parallel_tool_calls(&self) -> bool {
        true
    }

    fn handle<'a>(&'a self, call: ToolCall<'a>) -> ToolExecutorFuture<'a> {
        Box::pin(async move { Ok(json_output(read_skill(call.function_arguments()?)?)) })
    }
}

impl ToolExecutor for RunScriptTool {
    fn tool_name(&self) -> ToolName {
        ToolName::plain(RUN_SCRIPT)
    }

    fn spec(&self) -> ToolSpec {
        function_tool(
            RUN_SCRIPT,
            "Run a Python script bundled with the thermal-stack skill. Use this wherever the skill says to run `python3 <skill-dir>/scripts/NAME.py FILE`. No input file is needed.",
            &[
                ("script", "Script path, such as scripts/run_simulation.py."),
                (
                    "input",
                    "The JSON text that the skill says to put in the input file.",
                ),
            ],
            &["script", "input"],
        )
    }

    fn supports_parallel_tool_calls(&self) -> bool {
        true
    }

    fn handle<'a>(&'a self, call: ToolCall<'a>) -> ToolExecutorFuture<'a> {
        Box::pin(async move { Ok(json_output(run_script(call.function_arguments()?).await?)) })
    }
}

fn read_skill(arguments: &str) -> Result<Value, FunctionCallError> {
    let args: ReadSkillArgs = parse_args(arguments)?;
    let path = args.path.as_deref().unwrap_or(plugin::MAIN_DOCUMENT);
    let contents = plugin::document(path).ok_or_else(|| {
        FunctionCallError::RespondToModel(format!(
            "unknown document `{path}`; available: {}",
            plugin::document_names().join(", ")
        ))
    })?;
    Ok(json!({ "path": path, "contents": contents }))
}

async fn run_script(arguments: &str) -> Result<Value, FunctionCallError> {
    let args: RunScriptArgs = parse_args(arguments)?;
    let script = plugin::script(&args.script).ok_or_else(|| {
        FunctionCallError::RespondToModel(format!(
            "unknown script `{}`; available: {}",
            args.script,
            plugin::script_names().join(", ")
        ))
    })?;
    let output = python::run(script, &args.input)
        .await
        .map_err(FunctionCallError::RespondToModel)?;
    Ok(json!(output))
}

fn parse_args<T: for<'de> Deserialize<'de>>(arguments: &str) -> Result<T, FunctionCallError> {
    let arguments = if arguments.trim().is_empty() {
        "{}"
    } else {
        arguments
    };
    serde_json::from_str(arguments)
        .map_err(|error| FunctionCallError::RespondToModel(error.to_string()))
}

fn json_output(value: Value) -> Box<dyn ToolOutput> {
    Box::new(JsonToolOutput::new(value))
}

fn function_tool(
    name: &str,
    description: &str,
    fields: &[(&str, &str)],
    required: &[&str],
) -> ToolSpec {
    let properties = fields
        .iter()
        .map(|(name, description)| {
            (
                name.to_string(),
                JsonSchema::string(Some(description.to_string())),
            )
        })
        .collect::<BTreeMap<_, _>>();
    ToolSpec::Function(ResponsesApiTool {
        name: name.to_string(),
        description: description.to_string(),
        strict: false,
        defer_loading: None,
        parameters: JsonSchema::object(
            properties,
            Some(required.iter().map(ToString::to_string).collect()),
            Some(false.into()),
        ),
        output_schema: None,
    })
}

#[cfg(test)]
#[path = "tools_tests.rs"]
mod tests;
