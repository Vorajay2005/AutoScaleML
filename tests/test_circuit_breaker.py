"""
Unit tests for the CircuitBreaker pattern.
"""
import asyncio
import pytest
from app.services.circuit_breaker import CircuitBreaker, CircuitBreakerOpen, CircuitState


@pytest.fixture
def breaker():
    return CircuitBreaker(
        name="test",
        failure_threshold=3,
        recovery_timeout=1,  # 1 second for fast tests
    )


@pytest.mark.asyncio
class TestCircuitBreaker:

    async def test_initial_state_closed(self, breaker):
        assert breaker.state == CircuitState.CLOSED

    async def test_successful_calls_stay_closed(self, breaker):
        async def ok():
            return "ok"

        for _ in range(5):
            result = await breaker.call(ok)
            assert result == "ok"

        assert breaker.state == CircuitState.CLOSED

    async def test_failures_open_circuit(self, breaker):
        async def fail():
            raise ValueError("simulated failure")

        for _ in range(3):
            with pytest.raises(ValueError):
                await breaker.call(fail)

        assert breaker.state == CircuitState.OPEN

    async def test_open_circuit_rejects_immediately(self, breaker):
        async def fail():
            raise ValueError("simulated failure")

        # Trigger open
        for _ in range(3):
            with pytest.raises(ValueError):
                await breaker.call(fail)

        # Next call should be rejected with CircuitBreakerOpen
        async def success():
            return "ok"

        with pytest.raises(CircuitBreakerOpen):
            await breaker.call(success)

    async def test_recovery_to_half_open(self, breaker):
        async def fail():
            raise ValueError()

        for _ in range(3):
            with pytest.raises(ValueError):
                await breaker.call(fail)

        assert breaker.state == CircuitState.OPEN

        # Wait for recovery timeout
        await asyncio.sleep(1.1)

        async def success():
            return "recovered"

        result = await breaker.call(success)
        assert result == "recovered"
        assert breaker.state == CircuitState.CLOSED

    async def test_status_report(self, breaker):
        status = breaker.status()
        assert "name" in status
        assert "state" in status
        assert "failure_count" in status
        assert status["name"] == "test"
        assert status["state"] == CircuitState.CLOSED.value

    async def test_sync_function_works(self, breaker):
        def sync_ok():
            return 42

        result = await breaker.call(sync_ok)
        assert result == 42
