"""The headers X-Queve-* between the pieces (docs/design/custom-services.md, 4.10).

The door drops every X-Queve-* header that comes with a request before it passes it to the gateway.
"""

PREFIX = "x-queve-"

# The ticket of a deferred part (queve_common.ticket): the jobs service gives it with the part (portal/jobs/queue/door_queue.py,
# queue_for) and the internal mode of the door reads it (door/app.py).
TICKET = "X-Queve-Ticket"

# A deferred part that may not leave the servers of queve (portal/jobs/queue/door_queue.py): the door does not give it the slot of a
# machine of others. Only for the count of the slots: what keeps it inside is the route that its body names.
OWN = "X-Queve-Own"

# Whose a request at once is and how sensitive its data are, as the decision of the portal says: the door writes them, after
# removing any that came with the request, and the gateway passes them to its picker, which chooses the replica with them
# (queve_common.audience). The gateway removes them before any model server. Without them, only the servers of the service.
PROJECT = "X-Queve-Project"
SENSITIVITY = "X-Queve-Sensitivity"

# Of a model with an admission queue, that the door gave the request a slot of the replicas that everybody shares, and none of a
# donated GPU (door/admission.py): the picker leaves those out. One that has a slot of a donated GPU goes to it by its name.
SEAT = "X-Queve-Seat"
COMMON_SEAT = "common"

# Of a request at once or a deferred part, for the picker to choose the replica (gateway-picker/picker.py), written by the door as the
# ones above and removed as them: whether somebody waits for it («interactive» or «deferred»), and which one of its conversation it is:
# its digest and that of the one before, which only the door can make (door/conversation.py).
MODE = "X-Queve-Mode"
CONVERSATION = "X-Queve-Conversation"
