import { test } from "node:test";
import assert from "node:assert/strict";

import { guardedStart } from "./startGuard.js";
import { askPersist } from "./persistStorage.js";

function fakeMic() {
  const streams = [];
  return {
    streams,
    getUserMedia: () =>
      new Promise((resolve) =>
        setTimeout(() => {
          const track = { live: true, stop() { this.live = false; } };
          const stream = { getTracks: () => [track], track };
          streams.push(stream);
          resolve(stream);
        }, 5),
      ),
  };
}

test("double start: the second call returns early and only one mic stream opens", async () => {
  const mic = fakeMic();
  const flag = { current: false };
  const starting = [];
  let active = null;
  const start = () =>
    guardedStart(
      flag,
      async () => {
        active = await mic.getUserMedia();
        return "started";
      },
      (v) => starting.push(v),
    );
  const [a, b] = await Promise.all([start(), start()]);
  assert.equal(a, "started");
  assert.equal(b, undefined);
  assert.equal(mic.streams.length, 1);
  assert.equal(active, mic.streams[0]);
  assert.deepEqual(starting, [true, false], "Record disabled exactly while starting");
  assert.equal(flag.current, false);
});

test("guard is released after a failed start (permission denied) so Record works again", async () => {
  const flag = { current: false };
  await assert.rejects(
    guardedStart(flag, async () => {
      throw Object.assign(new Error("denied"), { name: "NotAllowedError" });
    }),
  );
  assert.equal(flag.current, false);
  let ran = false;
  await guardedStart(flag, async () => {
    ran = true;
  });
  assert.equal(ran, true);
});

test("persistent storage: granted, denied, unavailable", async () => {
  assert.equal(await askPersist(undefined), "unavailable");
  assert.equal(await askPersist({}), "unavailable");
  assert.equal(await askPersist({ persisted: async () => true, persist: async () => false }), "granted");
  assert.equal(await askPersist({ persisted: async () => false, persist: async () => true }), "granted");
  assert.equal(await askPersist({ persisted: async () => false, persist: async () => false }), "denied");
  assert.equal(await askPersist({ persist: async () => { throw new Error("x"); } }), "unavailable");
});
