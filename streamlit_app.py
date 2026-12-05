import os
import time
from datetime import datetime
import boto3
import streamlit as st
from botocore.exceptions import BotoCoreError, ClientError

# Estimated price per request in USD (S3 Standard, eu-west-1)
# PUT and LIST are billed per 1,000 requests, DELETE requests are free
PRICES = {
    "list_buckets": 0.005 / 1000,
    "put_object": 0.005 / 1000,
    "list_objects_v2": 0.005 / 1000,
    "delete_object": 0.0,
}

under_the_hood = st.session_state.setdefault("under_the_hood", [])


def add_under_the_hood(timestamp, service, event, comment):
    under_the_hood.append({"Time": timestamp, "Service": service, "Event": event, "Comment": comment})


def display_under_the_hood():
    with st.expander("Under the hood"):
        st.dataframe(under_the_hood, hide_index=True)


def call_s3(event, **kwargs):
    """Call an S3 method by name, log it under the hood and return the response."""
    start = time.perf_counter()
    response = getattr(s3, event)(**kwargs)
    latency_ms = (time.perf_counter() - start) * 1000
    add_under_the_hood(
        datetime.now(), "s3", event,
        f"request ID {response['ResponseMetadata']['RequestId']}, {latency_ms:.0f} ms, ~${PRICES[event]:.6f}",
    )
    return response


st.set_page_config(page_title="My S3 files", page_icon="🪣")
st.title("🪣 My S3 files")

# Stop with an error if an environment variable is missing
required = ["APP_USERNAME", "APP_PASSWORD", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_DEFAULT_REGION"]
missing = [name for name in required if not os.environ.get(name)]
if missing:
    st.error(f"Missing environment variables: {', '.join(missing)}")
    st.stop()

# Log in with the username and password from the environment variables
username = st.text_input("Username")
password = st.text_input("Password", type="password")
if username != os.environ["APP_USERNAME"] or password != os.environ["APP_PASSWORD"]:
    st.stop()

# boto3 reads AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY and AWS_DEFAULT_REGION from the environment
s3 = boto3.client("s3")

try:
    buckets = call_s3("list_buckets")["Buckets"]
except (ClientError, BotoCoreError) as e:
    st.error(f"Could not list the buckets: {e}")
    display_under_the_hood()
    st.stop()

bucket = st.selectbox("Bucket", [b["Name"] for b in buckets])

if "message" in st.session_state:
    st.success(st.session_state.pop("message"))

# Upload a file
st.subheader("Upload")
file = st.file_uploader("Choose a file")
if file is not None and st.button("Upload"):
    try:
        call_s3("put_object", Bucket=bucket, Key=file.name, Body=file.getvalue())
        st.success(f"Uploaded {file.name} to {bucket}")
    except (ClientError, BotoCoreError) as e:
        st.error(f"Could not upload the file: {e}")

# List the files
st.subheader("Files")
files = []
try:
    files = call_s3("list_objects_v2", Bucket=bucket).get("Contents", [])
except (ClientError, BotoCoreError) as e:
    st.error(f"Could not list the files: {e}")

if files:
    st.dataframe(
        [{"Name": f["Key"], "Size (bytes)": f["Size"], "Last modified": f["LastModified"]} for f in files],
        hide_index=True,
    )
else:
    st.info("This bucket is empty.")

# Delete a file
if files:
    st.subheader("Delete")
    key = st.selectbox("File to delete", [f["Key"] for f in files])
    if st.button("Delete"):
        try:
            call_s3("delete_object", Bucket=bucket, Key=key)
            st.session_state["message"] = f"Deleted {key}"
            st.rerun()  # run again so the table no longer shows the file
        except (ClientError, BotoCoreError) as e:
            st.error(f"Could not delete the file: {e}")

display_under_the_hood()
