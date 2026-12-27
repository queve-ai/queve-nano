// LibreChat keeps with each person the address of the server that identified them, and rejects
// them if it changes. Here there is only one server: when the address of the platform changes,
// its address changes with it.
const mongoose = require('/app/node_modules/mongoose');

async function main() {
  await mongoose.connect(process.env.MONGO_URI);
  const issuer = `${process.env.BASE_URL}/auth/realms/nano`;
  const changed = await mongoose.connection
    .collection('users')
    .updateMany(
      { provider: 'openid', openidIssuer: { $exists: true, $ne: issuer } },
      { $set: { openidIssuer: issuer } },
    );
  console.log(`People with the previous address: ${changed.modifiedCount}`);
  await mongoose.disconnect();
}

main().catch((problem) => {
  console.error(problem.message);
  process.exit(1);
});
