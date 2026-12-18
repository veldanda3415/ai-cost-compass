"""Google Cloud provider data and block calculators."""

BLOCKS: dict[str, str] = {
    "ai_models": "ai_cost_compass.providers.gcp.blocks.ai_models",
    "knowledge": "ai_cost_compass.providers.gcp.blocks.knowledge",
    "data": "ai_cost_compass.providers.gcp.blocks.data",
    "compute": "ai_cost_compass.providers.gcp.blocks.compute",
    "network_ops": "ai_cost_compass.providers.gcp.blocks.network_ops",
}
