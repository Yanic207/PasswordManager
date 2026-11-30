import string
import secrets

def passwortgenerator():
    buchstaben = string.ascii_letters
    zahlen = string.digits
    sonderzeichen = "!§$%&/()=?_-:.;,><"

    buckets = [buchstaben, zahlen, sonderzeichen]

    password = ""

    for i in range(16):
        bucket = secrets.choice(buckets)
        password += secrets.choice(bucket)

    return password