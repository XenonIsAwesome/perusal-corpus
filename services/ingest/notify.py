import logging

log = logging.getLogger(__name__)


def message(parcel, state):
    return f"{parcel} is {state}"


def notify(parcel, state):
    log.info(message(parcel, state))
