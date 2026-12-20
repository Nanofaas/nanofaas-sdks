package nanofaas

import (
	"context"
	"net/http"
	"strings"
	"testing"
	"time"
)

func TestInvokeSaturationPreservesReservations(t *testing.T) {
	rt := newLimitedTestRuntime(RuntimeSettings{MaxConcurrentHandlers: 1})
	rt.Register("never", func(context.Context, InvocationRequest) (any, error) {
		t.Error("rejected invocation started handler")
		return nil, nil
	})
	handler := occupyHandler(t, rt, true)
	defer handler.release()
	before := rt.limits.snapshot()
	response := invokeRequest(rt, strings.NewReader(`{"input":null}`))
	assertRuntimeError(t, response, http.StatusTooManyRequests,
		"RUNTIME_HANDLER_SATURATED", "Runtime handler capacity exhausted")
	if response.Header().Get("Retry-After") != "1" {
		t.Fatal("missing retry hint")
	}
	if got := rt.limits.snapshot(); got != before {
		t.Fatalf("handler accounting changed: %+v -> %+v", before, got)
	}
	handler.release()
	assertNoRuntimeLeaks(t, rt)
}

func occupyHandler(t *testing.T, rt *Runtime, full bool) *handlerReservation {
	t.Helper()
	if !full {
		return nil
	}
	handler := rt.limits.tryReserveHandler()
	if handler == nil {
		t.Fatal("fixture handler reservation failed")
	}
	handler.retainInput(128)
	return handler
}

func assertNoRuntimeLeaks(t *testing.T, rt *Runtime) {
	t.Helper()
	if got := rt.limits.snapshot(); got.activeHandlers != 0 || got.inputBytes != 0 || got.outputBytes != 0 {
		t.Fatalf("handler leak: %+v", got)
	}
}

func TestHandlerReleasesCapacityBeforeResultHandoff(t *testing.T) {
	for _, tc := range []struct {
		name         string
		panicHandler bool
	}{{"return", false}, {"panic", true}} {
		t.Run(tc.name, func(t *testing.T) {
			rt := newLimitedTestRuntime(RuntimeSettings{MaxConcurrentHandlers: 1})
			rt.Register("next", func(context.Context, InvocationRequest) (any, error) { return "ok", nil })
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			result := make(chan handlerOutcome)
			reservation := occupyHandler(t, rt, true)
			go runHandler(ctx, func(context.Context, InvocationRequest) (any, error) {
				if tc.panicHandler {
					panic("expected")
				}
				return "done", nil
			}, InvocationRequest{}, reservation, result)

			// Keep the receiver blocked until another request has used the same slot.
			deadline, stop := context.WithTimeout(ctx, 2*time.Second)
			defer stop()
			if err := rt.limits.waitForHandlers(deadline); err != nil {
				t.Fatalf("handler still reserved before handoff: %v", err)
			}
			assertNoRuntimeLeaks(t, rt)
			if rec := invokeRequest(rt, strings.NewReader(`{"input":null}`)); rec.Code != http.StatusOK {
				t.Fatalf("next invocation status %d", rec.Code)
			}
			select {
			case got := <-result:
				if (got.err != nil) != tc.panicHandler || (!tc.panicHandler && got.output != "done") {
					t.Fatalf("unexpected result: %+v", got)
				}
			case <-deadline.Done():
				t.Fatal("missing handler result")
			}
			assertNoRuntimeLeaks(t, rt)
		})
	}
}
