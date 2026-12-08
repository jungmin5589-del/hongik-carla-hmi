"""Scenario effect durations shared by state publication and completion."""
def horn_duration(profile):
    return 3.0 if profile == "night" else 2.2 if profile == "congestion" else .4
