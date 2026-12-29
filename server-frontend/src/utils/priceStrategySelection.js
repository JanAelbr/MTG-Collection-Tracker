export function createPriceStrategySelector({
  getStrategy,
  setStrategy,
  saveStrategy,
  reload,
}) {
  let seq = 0;
  let queue = Promise.resolve();

  function select(strategyId) {
    const next = String(strategyId || "").trim();
    if (!next || next === getStrategy()) {
      return queue;
    }
    setStrategy(next);
    const requestId = ++seq;
    queue = queue.catch(() => {}).then(async () => {
      if (requestId !== seq) {
        return;
      }
      try {
        await saveStrategy(next);
        if (requestId !== seq) {
          return;
        }
        await reload();
      } catch (error) {
        if (requestId === seq) {
          await reload();
        }
        throw error;
      }
    });
    return queue;
  }

  return { select };
}

export function strategyFromCard(cardStrategy, pendingStrategy, fallback = "trend") {
  const pending = String(pendingStrategy || "").trim();
  const server = String(cardStrategy || "").trim() || fallback;
  if (pending && pending !== server) {
    return pending;
  }
  return server;
}
