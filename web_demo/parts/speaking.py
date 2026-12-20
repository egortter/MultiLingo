def get_prompt(user_id):
    """Здесь можно подобрать ситуацию для текущего урока ученика."""
    return {
        "situation": "Разговор на улице",
        "instruction": (
            "Ты в Лондоне и ищешь вокзал. Прохожий предлагает помощь. "
            "Ответь ему вслух и спроси дорогу."
        ),
        "line": "Hi there! Can I help you?",
        "example": "Yes, please! How do I get to the station?",
    }
