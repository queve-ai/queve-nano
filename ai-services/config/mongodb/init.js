// The users of MongoDB, the database of the chat (docs/design/software-architecture.md, 2.5). Run by the service
// mongodb-init at every start of the deployment, with the network of the container of MongoDB: its connection comes
// from localhost. Idempotent, and it also works on a database made before, without users:
//   - root (role root), only for this script: made the first time through the localhost exception of MongoDB, which
//     lets a connection from localhost create the first user while there is none;
//   - librechat (readWrite on the database LibreChat): LibreChat, the portal, the purge, the backups, the screenshots
//     of the guides and the tests. Its password is set again each time, so a new CHAT_DB_PASSWORD is applied.
const rootPassword = process.env.MONGODB_ROOT_PASSWORD;
const chatPassword = process.env.CHAT_DB_PASSWORD;
if (!rootPassword || !chatPassword) {
  throw new Error("MONGODB_ROOT_PASSWORD and CHAT_DB_PASSWORD are needed (scripts/setup.sh adds them to the secrets file)");
}

const admin = db.getSiblingDB("admin");
let created = false;
try {
  admin.auth("root", rootPassword);
} catch (error) {
  // Without users, the localhost exception allows exactly this; with users, the password of root has changed.
  try {
    admin.createUser({ user: "root", pwd: rootPassword, roles: ["root"] });
  } catch (createError) {
    throw new Error("root of MongoDB does not enter with MONGODB_ROOT_PASSWORD, and it already exists: "
      + "was the password changed in the secrets file? (" + createError.message + ")");
  }
  admin.auth("root", rootPassword);
  created = true;
}

const chat = db.getSiblingDB("LibreChat");
const roles = [{ role: "readWrite", db: "LibreChat" }];
if (chat.getUser("librechat")) {
  chat.updateUser("librechat", { pwd: chatPassword, roles });
} else {
  chat.createUser({ user: "librechat", pwd: chatPassword, roles });
  created = true;
}
print(created ? "users of MongoDB created" : "users of MongoDB ready");
