// A pipeline as data (ABI 92; Docs/Tasks/Design/Shader_Preparation.md): everything the driver is given to compile one,
// and nothing of the objects it was made from. The compile threads make a twin from it (pipeline_prime.h), the door
// notes it (pipeline_door.h), and as bytes it goes into a list that another process or a later start compiles.
//
// - Three kinds: QRhi's graphics and compute pipelines, and the core's own mesh pipeline (mesh_shader_pass.h).
// - A shader is named by the BLAKE2b-256 of the SPIR-V the driver gets (Python: hashlib.blake2b(code, digest_size=32)),
//   on either backend: a pack baked again without a change of its code keeps its name. It is hashed once a process,
//   whoever asks first; 30 MB of packs take 60 ms in all. A pack's other code (GLSL) is no part of the recipe.
// - The bytes: "SRPR", the form's number, then every field as little-endian 32-bit words, written and read by one list
//   of fields (pipeline_recipe.cpp), so no field can be written and not read. The key is the BLAKE2b-256 of the bytes:
//   the same in every process and at every start. A change of the fields raises kRecipeForm.
// - Beside it stays the fast `key`, of the shaders alone and of this process: two recipes of one are never compiled at
//   the same time (job_service.h).
// - A recipe read from bytes is `foreign` and holds its shaders' names alone. Nothing of it is believed (ABI 93): it
//   reads only as a kind with its own stages, each once, and what goes with them; supplyRecipe finds the code by its
//   name, in the packs given or among the core's own shaders, which are in no pack, and reads the entry points, the
//   capabilities and the mesh limits from the code itself. A recipe that says anything else of its code is refused, so
//   what is then asked of this card (recipeFits) is what the driver would really get.
// Pure functions, any thread.
#pragma once

#include <rhi/qrhi.h>
#include <rhi/qshader.h>

#include <QtCore/QByteArray>
#include <QtCore/QJsonObject>
#include <QtCore/QList>
#include <QtCore/QString>

namespace srpss_core {

constexpr quint32 kRecipeForm = 1;

// What a mesh or task stage's SPIR-V says of itself (read by readMeshStage, mesh_shader_pass.h).
struct MeshTexture
{
    int binding = -1;
    int dimensions = 0;                      // 2 (sampler2D), 3 (sampler3D) or 6 (samplerCube)
    bool compares = false;                   // a sampler2DShadow
};
struct MeshStageInfo
{
    bool valid = false;
    bool task = false;
    quint32 localSize[3] = { 1, 1, 1 };
    quint32 maxVertices = 0;                 // a mesh stage's declared outputs
    quint32 maxPrimitives = 0;
    QList<int> uniforms;                     // the bindings it reads, by kind
    QList<int> storage;
    QList<MeshTexture> textures;             // ABI 95
    QList<int> outputs;                      // the locations a mesh stage writes
    QList<int> perTriangle;                  // of them, those with one value a triangle (ABI 95)
    bool invariant = false;                  // its positions are the same bits in every pipeline (ABI 95)
    bool reads(int binding) const;           // whichever kind it is
    QJsonObject toJson() const;
};

enum class PipelineKind : quint32 { Graphics = 0, Compute = 1, Mesh = 2 };

// The stages QRhi does not know, after QRhiShaderStage's own types (Vertex 0 to Compute 5). A binding's stages are one
// bit for each of them, as QRhiShaderResourceBinding::StageFlags already are.
constexpr int kTaskStage = 6;
constexpr int kMeshStage = 7;

struct RecipeStage
{
    int type = 0;                            // QRhiShaderStage::Type, kTaskStage or kMeshStage
    QShader::Variant variant = QShader::StandardShader;
    QShader shader;                          // graphics and compute
    QByteArray spirv;                        // the mesh kind: the code itself
    QByteArray code;                         // its name, 32 bytes: known in the bytes and in a recipe read from them
};

struct RecipeBinding
{
    int binding = 0;
    quint32 stages = 0;
    int type = 0;                            // QRhiShaderResourceBinding::Type
    int count = 1;                           // a sampled texture array's size
    bool dynamicOffset = false;              // VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC
};

struct PipelineRecipe
{
    bool usable = false;
    QString why;                             // unusable: the reason
    bool foreign = false;                    // read from bytes
    PipelineKind kind = PipelineKind::Graphics;
    int backend = 0;                         // QRhi::Implementation
    quint32 flags = 0;                       // QRhiGraphicsPipeline::Flags or QRhiComputePipeline::Flags
    QList<RecipeStage> stages;
    QList<RecipeBinding> bindings;           // by number
    QList<quint32> capabilities;             // what the shaders ask of the device; known with their names
    // Graphics and mesh (the mesh kind: culling to depth bias, the sample count and the render pass).
    QRhiGraphicsPipeline::Topology topology = QRhiGraphicsPipeline::Triangles;
    QRhiGraphicsPipeline::CullMode cullMode = QRhiGraphicsPipeline::None;
    QRhiGraphicsPipeline::FrontFace frontFace = QRhiGraphicsPipeline::CCW;
    QList<QRhiGraphicsPipeline::TargetBlend> blends;
    bool depthTest = false;
    bool depthWrite = false;
    bool depthClamp = false;
    QRhiGraphicsPipeline::CompareOp depthOp = QRhiGraphicsPipeline::Less;
    int depthBias = 0;
    float slopeScaledDepthBias = 0.0f;
    bool stencilTest = false;
    QRhiGraphicsPipeline::StencilOpState stencilFront;
    QRhiGraphicsPipeline::StencilOpState stencilBack;
    quint32 stencilReadMask = 0xFF;
    quint32 stencilWriteMask = 0xFF;
    int sampleCount = 1;
    float lineWidth = 1.0f;
    int patchControlPointCount = 3;
    QRhiGraphicsPipeline::PolygonMode polygonMode = QRhiGraphicsPipeline::Fill;
    QRhiVertexInputLayout input;
    QList<quint32> renderPass;               // QRhiRenderPassDescriptor::serializedFormat(); OpenGL's is empty
    // The mesh kind: what its stages ask of the device's limits, as their code says it.
    MeshStageInfo mesh;
    MeshStageInfo task;                      // valid: it has one
    // The shaders' fast hash (0: not known yet, or a self-test's that matches nothing).
    size_t key = 0;
};

// Of a configured pipeline, created or not. Unusable with the reason: one no twin can be made alike for.
PipelineRecipe pipelineRecipe(const QRhiGraphicsPipeline *pipeline);
PipelineRecipe pipelineRecipe(const QRhiComputePipeline *pipeline);
// Everything of the recipe set on a new pipeline but its bindings and its render pass.
void configurePipeline(const PipelineRecipe &recipe, QRhiGraphicsPipeline *pipeline);
void configurePipeline(const PipelineRecipe &recipe, QRhiComputePipeline *pipeline);
// `key`, once the shaders are there.
void keyRecipe(PipelineRecipe *recipe);

// The bytes (empty: the recipe is unusable) and their key (32 bytes).
QByteArray recipeBytes(const PipelineRecipe &recipe);
QByteArray recipeKey(const QByteArray &bytes);
// False with the reason: another form, cut short, a value no pipeline has, or values no pipeline has together. The
// shaders are names alone.
bool readRecipe(const QByteArray &bytes, PipelineRecipe *out, QString *why);
// What an owner of a list needs of a recipe: its kind and backend, its shaders' names, what it asks of a card.
QJsonObject recipeJson(const PipelineRecipe &recipe);
// The code of every shader a read recipe names: from `packs` (a .qsb or a stage's bare SPIR-V each), else the core's own.
// False with the reason: nobody holds one, or it is not what the recipe says of it.
bool supplyRecipe(PipelineRecipe *recipe, const QList<QByteArray> &packs, QString *why);
// Whether this QRhi's device can compile it, asked of the device's facts and never of the driver.
bool recipeFits(QRhi *rhi, const PipelineRecipe &recipe, QString *why);

// Where a list of recipes holds, and nothing else: the card, its driver with the id of its cache, Qt and the bytes'
// form. Under another one nothing on the list is ready. Of a device the core made; empty for another.
QJsonObject pipelineHeadJson(quint64 device);

// The name of a pack's code (a .qsb's standard variant, or bare SPIR-V); empty: it holds none.
QByteArray packCodeName(const QByteArray &pack);
// The core's own shaders, each file's name with its code's: {"mode.vert": "<hex>", ...}.
QJsonObject coreShaderNames();
// How many codes this process has hashed.
int shaderCodesHashed();

} // namespace srpss_core
