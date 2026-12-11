"""Performance layer (sits ABOVE the frozen A-D animation system).

script.py    PerformanceScript: characters, beats (line / reaction / pause), sound cues
director.py  script -> voices -> measured timeline -> ordinary ScenePlan actions + audio plan
lipsync.py   post-pass on the solver's mouth shape keys inside speech windows only
"""
