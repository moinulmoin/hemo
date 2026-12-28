use std::fmt::Write;
use std::fs;
use wgc::naga::{
    back::{pipeline_constants, spv},
    front::wgsl,
    proc::{BoundsCheckPolicies, BoundsCheckPolicy::Restrict},
    valid::{Capabilities, ValidationFlags, Validator},
};

fn main() {
    let text = fs::read_to_string("shaders.wgsl.inc").unwrap();
    let mut parse = wgsl::Options::new();
    parse.capabilities = Capabilities::SHADER_FLOAT16_IN_FLOAT32;
    let module = wgsl::Frontend::new_with_options(parse)
        .parse(&text)
        .unwrap();
    assert!(module.overrides.is_empty());
    let info = Validator::new(
        ValidationFlags::all(),
        Capabilities::SHADER_FLOAT16_IN_FLOAT32,
    )
    .validate(&module)
    .unwrap();
    let interface = wgc::validation::Interface::new(&module, &info, Default::default());
    fs::write("interface.bin", interface.freeze()).unwrap();
    let binding_map = module
        .global_variables
        .iter()
        .filter_map(|(_, var)| {
            let b = var.binding?;
            Some((
                b,
                spv::BindingInfo {
                    descriptor_set: b.group,
                    binding: b.binding,
                    binding_array_size: None,
                },
            ))
        })
        .collect();
    let options = spv::Options {
        flags: spv::WriterFlags::FORCE_POINT_SIZE,
        lang_version: (1, 3),
        fake_missing_bindings: false,
        binding_map,
        capabilities: Some(
            [
                spv::Capability::Shader,
                spv::Capability::Matrix,
                spv::Capability::ImageQuery,
                spv::Capability::DerivativeControl,
            ]
            .into_iter()
            .collect(),
        ),
        bounds_check_policies: BoundsCheckPolicies {
            index: Restrict,
            buffer: Restrict,
            image_load: Restrict,
            binding_array: Restrict,
        },
        use_storage_input_output_16: false,
        ..Default::default()
    };
    let mut shaders = String::from("match (naga_stage, stage.entry_point) {\n");
    for ep in &module.entry_points {
        let (m, i) = pipeline_constants::process_overrides(
            &module,
            &info,
            Some((ep.stage, &ep.name)),
            &Default::default(),
        )
        .unwrap();
        let pipeline = spv::PipelineOptions {
            entry_point: ep.name.clone(),
            shader_stage: ep.stage,
        };
        let words = spv::write_vec(&m, &i, &options, Some(&pipeline)).unwrap();
        let bytes: Vec<_> = words.iter().flat_map(|w| w.to_le_bytes()).collect();
        fs::write(format!("{}.spv", ep.name), bytes).unwrap();
        writeln!(
            shaders,
            "(naga::ShaderStage::{:?}, {:?}) => &{:?},",
            ep.stage, ep.name, words
        )
        .unwrap();
    }
    shaders.push_str("_ => return Err(crate::PipelineError::EntryPoint(naga_stage)),\n}");
    fs::write("shaders.rs", shaders).unwrap();
}
