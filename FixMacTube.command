#!/bin/bash
# Double-click in Finder to make everything in this MacTube folder writable
# for both Mac accounts (sande and sandeepprasad, both in group "staff").
# Asks for an administrator password once.

TARGET="$(cd "$(dirname "$0")" && pwd)"
ACE="group:staff allow list,add_file,search,delete,add_subdirectory,delete_child,readattr,writeattr,readextattr,writeextattr,readsecurity,file_inherit,directory_inherit"

echo "Fixing permissions in: $TARGET"
echo "Enter your Mac password if asked (typing is invisible)."
echo

sudo -v || { echo "Password not accepted. Nothing changed."; read -n 1 -s -r -p "Press any key to close..."; exit 1; }

# 1. Normal Unix permissions: read + write for group and others.
sudo chmod -R g+rwX,o+rwX "$TARGET"

# 2. Inheritable ACL so NEW files/folders added later are writable by the
#    staff group automatically. The old entry is removed first so repeated
#    runs don't stack duplicates.
sudo chmod -R -a "$ACE" "$TARGET" 2>/dev/null
sudo chmod -R +a "$ACE" "$TARGET"

# 3. Report anything still not group-writable.
LEFT=$(find "$TARGET" ! -perm -g+w ! -name .DS_Store 2>/dev/null | wc -l | tr -d ' ')
echo
if [ "$LEFT" = "0" ]; then
  echo "Done. Everything in the MacTube folder is writable for both accounts."
else
  echo "Done, but $LEFT item(s) are still not group-writable:"
  find "$TARGET" ! -perm -g+w ! -name .DS_Store 2>/dev/null | head -20
fi
echo
read -n 1 -s -r -p "Press any key to close..."
echo