import pytest
from pydantic import ValidationError
from app.models import CreateTaskRequest

def test_accepts_argv_command():
    request = CreateTaskRequest(command=["python", "-c", "print('hello')"])
    assert request.command[0] == "python"
    assert request.working_directory == "/workspace"

def test_rejects_empty_command():
    with pytest.raises(ValidationError):
        CreateTaskRequest(command=[])

def test_rejects_empty_argument():
    with pytest.raises(ValidationError):
        CreateTaskRequest(command=["python", ""])

def test_rejects_nul_byte():
    with pytest.raises(ValidationError):
        CreateTaskRequest(command=["python\x00"])

def test_rejects_too_many_arguments():
    with pytest.raises(ValidationError):
        CreateTaskRequest(command=["x"] * 33)
