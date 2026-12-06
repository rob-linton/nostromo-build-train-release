import boto3, json, time
o = boto3.Session(profile_name='ExampleOrg-mgmt', region_name='us-east-1').client('organizations')
a = json.load(open('/var/tmp/lane-fleet/create-acct.json'))
r = o.create_account(**a)['CreateAccountStatus']; print(r['Id'], r['State'], r['RequestedTimestamp'])
for _ in range(60):
    s = o.describe_create_account_status(CreateAccountRequestId=r['Id'])['CreateAccountStatus']
    if s['State'] != 'IN_PROGRESS': break
    time.sleep(5)
print(s['State'], s.get('AccountId'), s.get('FailureReason'), s.get('CompletedTimestamp'))
