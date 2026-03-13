def message(parcel, state):
    return f"{parcel} is {state}"


def notify(parcel, state):
    print(message(parcel, state))
