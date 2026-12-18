import __main__ as m

from gga_agent.planner import OSAtlasBackend

p3_planner_backend = None
if m.planner_model is not None and m.planner_processor is not None:
    p3_planner_backend = OSAtlasBackend(m.planner_model, m.planner_processor)
