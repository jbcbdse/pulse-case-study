try {
  const status = rs.status();
  const host = status.members[0].name;
  if (host === "127.0.0.1:27017") {
    print("Replica set already configured for local access.");
  } else {
    const cfg = rs.conf();
    cfg.members[0].host = "127.0.0.1:27017";
    rs.reconfig(cfg, { force: true });
    print("Replica set reconfigured to 127.0.0.1:27017");
  }
} catch (e) {
  rs.initiate({
    _id: "rs0",
    members: [{ _id: 0, host: "127.0.0.1:27017" }],
  });
  print("Replica set initialized with 127.0.0.1:27017");
}
