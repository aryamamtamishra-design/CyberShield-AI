from location_clues import mentions, number_plan

def test_sender():
    assert number_plan('+91')[0]=='India'
    assert number_plan('+1')[0]=='Shared code'
    assert number_plan('+44 20 7946 0958')==('United Kingdom','London')
    for v in ('','BANK','12345','+999','unknown +91'):
        assert number_plan(v)[0]=='Unknown'

def test_places():
    assert mentions('Go to https://nagpur.example/pune or nagpur@example.org')==[]
    assert [p[:2] for p in mentions('Nagpur, Mumbai, Nagpur')]==[('Nagpur','Maharashtra'),('Mumbai','Maharashtra')]
    assert mentions('Your bank account will be blocked. Verify your OTP immediately.')==[]

if __name__=='__main__':
    test_sender()
    test_places()
