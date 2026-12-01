from django.core import mail
from django.utils import timezone
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from datetime import timedelta
import re
import tempfile
import uuid
from types import SimpleNamespace
from urllib.parse import urlparse
from unittest.mock import patch
from django.core.files.uploadedfile import SimpleUploadedFile

from .models import Credentials, EmailOTP, Nominee, NomineeRole, User, UserProfile, VaultItem
from .serializers import CredentialsSerializer, LegacyAIAccessSerializer, VaultItemSerializer


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class RegistrationVerificationTests(TestCase):
	def setUp(self):
		self.client = APIClient()
		self.registration_data = {
			'full_name': 'Test Person',
			'email': 'test@example.com',
			'password': 'StrongPass1!',
			'gender': 'Other',
		}

	def test_registration_creates_inactive_user_and_sends_code(self):
		response = self.client.post('/api/register/', self.registration_data, format='json')

		self.assertEqual(response.status_code, 201)
		user = User.objects.get(email=self.registration_data['email'])
		self.assertFalse(user.is_active)
		self.assertTrue(UserProfile.objects.filter(user=user).exists())
		self.assertEqual(EmailOTP.objects.filter(user=user, purpose='register').count(), 1)
		self.assertEqual(len(mail.outbox), 1)

	def test_verification_activates_user_and_returns_tokens(self):
		self.client.post('/api/register/', self.registration_data, format='json')
		user = User.objects.get(email=self.registration_data['email'])
		otp = EmailOTP.objects.get(user=user, purpose='register')

		response = self.client.post('/api/register/verify/', {
			'email': user.email,
			'otp': otp.otp_code,
		}, format='json')

		self.assertEqual(response.status_code, 200)
		self.assertTrue(response.data['access'])
		self.assertTrue(response.data['refresh'])
		user.refresh_from_db()
		otp.refresh_from_db()
		self.assertTrue(user.is_active)
		self.assertTrue(otp.is_used)

	def test_weak_password_is_rejected(self):
		data = {**self.registration_data, 'password': 'password'}

		response = self.client.post('/api/register/', data, format='json')

		self.assertEqual(response.status_code, 400)
		self.assertIn('password', response.data)

	def test_invalid_phone_is_rejected(self):
		data = {**self.registration_data, 'phone': '123'}

		response = self.client.post('/api/register/', data, format='json')

		self.assertEqual(response.status_code, 400)
		self.assertIn('phone', response.data)

	def test_duplicate_email_is_rejected(self):
		self.client.post('/api/register/', self.registration_data, format='json')

		response = self.client.post('/api/register/', self.registration_data, format='json')

		self.assertEqual(response.status_code, 400)
		self.assertIn('email', response.data)

	def test_nominee_can_be_invited_with_name_and_email_only(self):
		owner = User.objects.create_user(
			username='owner@example.com',
			email='owner@example.com',
			password='StrongPass1!',
			first_name='Vault Owner',
		)
		self.client.force_authenticate(user=owner)

		response = self.client.post('/nominees/', {
			'nominee_name': 'Trusted Person',
			'nominee_email': 'nominee@example.com',
		}, format='json')

		self.assertEqual(response.status_code, 201)
		self.assertTrue(response.data['invitation_sent'])
		self.assertEqual(response.data['nominee_phone'], '')
		self.assertEqual(response.data['relationship'], 'other')
		self.assertTrue(NomineeRole.objects.filter(nominee_id=response.data['id'], role='witness').exists())
		self.assertEqual(len(mail.outbox), 1)

	def test_onboarding_saves_timeout_for_authenticated_user(self):
		user = User.objects.create_user(
			username='owner@example.com',
			email='owner@example.com',
			password='StrongPass1!',
		)
		profile = UserProfile.objects.create(user=user)
		self.client.force_authenticate(user=user)

		response = self.client.patch('/api/onboarding/complete/', {
			'timeout_days': 30,
			'onboarding_completed': True,
		}, format='json')

		self.assertEqual(response.status_code, 200)
		profile.refresh_from_db()
		self.assertEqual(profile.timeout_days, 30)
		self.assertTrue(profile.onboarding_completed)

	def test_profile_settings_can_read_and_update_timeout_days(self):
		user = User.objects.create_user(
			username='settings-owner@example.com',
			email='settings-owner@example.com',
			password='StrongPass1!',
		)
		profile = UserProfile.objects.create(user=user, timeout_days=14)
		self.client.force_authenticate(user=user)

		get_response = self.client.get('/api/user/settings/')
		self.assertEqual(get_response.status_code, 200)
		self.assertEqual(get_response.data['timeout_days'], 14)

		patch_response = self.client.patch('/api/user/settings/', {
			'timeout_days': 30,
		}, format='json')
		self.assertEqual(patch_response.status_code, 200)
		profile.refresh_from_db()
		self.assertEqual(profile.timeout_days, 30)

	def test_profile_settings_reject_invalid_timeout_and_frozen_status(self):
		user = User.objects.create_user(
			username='frozen-settings-owner@example.com',
			email='frozen-settings-owner@example.com',
			password='StrongPass1!',
		)
		profile = UserProfile.objects.create(user=user, status='warning')
		self.client.force_authenticate(user=user)

		frozen_response = self.client.patch('/api/user/settings/', {
			'timeout_days': 30,
		}, format='json')
		self.assertEqual(frozen_response.status_code, 409)

		profile.status = 'active'
		profile.save(update_fields=['status'])
		invalid_response = self.client.patch('/api/user/settings/', {
			'timeout_days': 0,
		}, format='json')
		self.assertEqual(invalid_response.status_code, 400)
		profile.refresh_from_db()
		self.assertEqual(profile.timeout_days, 7)

	def test_ten_second_timer_is_local_test_only_and_can_be_disabled(self):
		user = User.objects.create_user(
			username='test-timer-owner@example.com',
			email='test-timer-owner@example.com',
			password='StrongPass1!',
		)
		profile = UserProfile.objects.create(user=user, timeout_days=14)
		self.client.force_authenticate(user=user)

		with override_settings(TEST_RELEASE_TIMER_ENABLED=True):
			enabled = self.client.get('/api/user/settings/')
			self.assertTrue(enabled.data['test_release_timer_enabled'])
			test_timer = self.client.patch('/api/user/settings/', {
				'timeout_seconds': 10,
			}, format='json')
			self.assertEqual(test_timer.status_code, 200)
			self.assertEqual(test_timer.data['timeout_seconds'], 10)

			normal_timer = self.client.patch('/api/user/settings/', {
				'timeout_days': 21,
			}, format='json')
			self.assertEqual(normal_timer.status_code, 200)
			profile.refresh_from_db()
			self.assertEqual(profile.timeout_days, 21)
			self.assertIsNone(profile.timeout_seconds)

		with override_settings(TEST_RELEASE_TIMER_ENABLED=False):
			disabled = self.client.get('/api/user/settings/')
			self.assertFalse(disabled.data['test_release_timer_enabled'])
			rejected = self.client.patch('/api/user/settings/', {
				'timeout_seconds': 10,
			}, format='json')
			self.assertEqual(rejected.status_code, 400)

	def test_authenticated_user_can_change_password(self):
		user = User.objects.create_user(
			username='password-owner@example.com',
			email='password-owner@example.com',
			password='StrongPass1!',
		)
		self.client.force_authenticate(user=user)

		response = self.client.put('/api/user/change-password/', {
			'old_password': 'StrongPass1!',
			'new_password': 'BetterSecurePass42!',
			'confirm_password': 'BetterSecurePass42!',
		}, format='json')

		self.assertEqual(response.status_code, 200)
		user.refresh_from_db()
		self.assertTrue(user.check_password('BetterSecurePass42!'))

	def test_password_change_rejects_incorrect_current_password(self):
		user = User.objects.create_user(
			username='wrong-password-owner@example.com',
			email='wrong-password-owner@example.com',
			password='StrongPass1!',
		)
		self.client.force_authenticate(user=user)

		response = self.client.put('/api/user/change-password/', {
			'old_password': 'incorrect',
			'new_password': 'BetterSecurePass42!',
			'confirm_password': 'BetterSecurePass42!',
		}, format='json')

		self.assertEqual(response.status_code, 400)
		user.refresh_from_db()
		self.assertTrue(user.check_password('StrongPass1!'))

	def test_password_reset_request_sends_link_without_exposing_account_existence(self):
		user = User.objects.create_user(
			username='reset-owner@example.com',
			email='reset-owner@example.com',
			password='StrongPass1!',
		)

		response = self.client.post('/api/password-reset/', {
			'email': user.email,
		}, format='json')
		self.assertEqual(response.status_code, 200)
		self.assertEqual(len(mail.outbox), 1)
		self.assertIn('/set-password/', mail.outbox[0].body)
		reset_link = re.search(r'https?://\S+', mail.outbox[0].body).group()
		reset_path = urlparse(reset_link).path.replace(
			'/set-password/',
			'/api/set-password/',
			1,
		)
		reset_response = self.client.post(reset_path, {
			'password': 'ResetPassword42!',
			'confirm_password': 'ResetPassword42!',
		}, format='json')
		self.assertEqual(reset_response.status_code, 200)
		user.refresh_from_db()
		self.assertTrue(user.check_password('ResetPassword42!'))

		unknown_response = self.client.post('/api/password-reset/', {
			'email': 'not-registered@example.com',
		}, format='json')
		self.assertEqual(unknown_response.status_code, 200)
		self.assertEqual(unknown_response.data['message'], response.data['message'])
		self.assertEqual(len(mail.outbox), 1)

	def test_login_returns_jwt_tokens_for_active_user(self):
		user = User.objects.create_user(
			username='active@example.com',
			email='active@example.com',
			password='StrongPass1!',
			first_name='Active',
			last_name='User',
		)
		UserProfile.objects.create(user=user)

		response = self.client.post('/api/login/', {
			'email': 'active@example.com',
			'password': 'StrongPass1!',
		}, format='json')

		self.assertEqual(response.status_code, 200)
		self.assertIn('access', response.data)
		self.assertIn('refresh', response.data)
		self.assertFalse(response.data.get('onboarding_completed', True))

	def test_login_marks_only_accepted_beneficiaries_for_beneficiary_ui(self):
		user = User.objects.create_user(
			username='beneficiary-login@example.com',
			email='beneficiary-login@example.com',
			password='StrongPass1!',
		)
		owner = User.objects.create_user(
			username='inviting-owner@example.com',
			email='inviting-owner@example.com',
			password='StrongPass1!',
		)
		nominee = Nominee.objects.create(
			user=owner,
			nominee_name='Beneficiary Login',
			nominee_email=user.email,
			login_account=user,
			relationship='friend',
		)
		NomineeRole.objects.create(
			nominee=nominee,
			role='beneficiary',
			consent_status='pending',
		)

		pending_response = self.client.post('/api/login/', {
			'email': user.email,
			'password': 'StrongPass1!',
		}, format='json')
		self.assertEqual(pending_response.status_code, 200)
		self.assertFalse(pending_response.data['is_beneficiary_account'])

		nominee.roles.update(consent_status='accepted')
		accepted_response = self.client.post('/api/login/', {
			'email': user.email,
			'password': 'StrongPass1!',
		}, format='json')
		self.assertEqual(accepted_response.status_code, 200)
		self.assertTrue(accepted_response.data['is_beneficiary_account'])


@override_settings(
	TEST_RELEASE_TIMER_ENABLED=True,
	EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
)
class AcceleratedReleaseTimerTests(TestCase):
	def setUp(self):
		self.media_dir = tempfile.TemporaryDirectory()
		media_override = override_settings(MEDIA_ROOT=self.media_dir.name)
		media_override.enable()
		self.addCleanup(media_override.disable)
		self.addCleanup(self.media_dir.cleanup)

		self.owner = User.objects.create_user(
			username='timer-owner@example.com',
			email='timer-owner@example.com',
			password='StrongPass1!',
		)
		self.profile = UserProfile.objects.create(
			user=self.owner,
			last_seen=timezone.now() - timedelta(seconds=11),
			timeout_seconds=10,
		)
		nominee = Nominee.objects.create(
			user=self.owner,
			nominee_name='Timer Beneficiary',
			nominee_email='timer-beneficiary@example.com',
		)
		NomineeRole.objects.create(
			nominee=nominee,
			role='beneficiary',
			consent_status='accepted',
		)
		self.item = VaultItem.objects.create(
			user=self.owner,
			title='Locked test file',
			file=SimpleUploadedFile('timer-test.txt', b'not released'),
			recipient=nominee,
			release_type='killswitch',
		)

	def test_test_timer_starts_warning_and_never_releases_without_witness_votes(self):
		from killswitch.tasks import check_all_heartbeats

		with patch('killswitch.tasks.send_legacy_warning_email'):
			with self.captureOnCommitCallbacks(execute=True):
				check_all_heartbeats()

		self.profile.refresh_from_db()
		self.item.refresh_from_db()
		self.assertEqual(self.profile.status, 'warning')
		self.assertFalse(self.item.is_sent)

		self.profile.warning_start = timezone.now() - timedelta(seconds=11)
		self.profile.save(update_fields=['warning_start'])
		with patch('killswitch.tasks.send_witness_verification_requests') as request_witnesses:
			with self.captureOnCommitCallbacks(execute=True):
				check_all_heartbeats()

		request_witnesses.assert_called_once()
		self.profile.refresh_from_db()
		self.item.refresh_from_db()
		self.assertEqual(self.profile.status, 'warning')
		self.assertFalse(self.item.is_sent)

	@override_settings(TEST_RELEASE_TIMER_ENABLED=False)
	def test_standard_warning_snapshots_at_least_two_witnesses(self):
		self.profile.last_seen = timezone.now() - timedelta(days=8)
		self.profile.witness_quorum = 1
		self.profile.save(update_fields=['last_seen', 'witness_quorum'])

		from killswitch.tasks import check_all_heartbeats

		with patch('killswitch.tasks.send_legacy_warning_email'):
			with self.captureOnCommitCallbacks(execute=True):
				check_all_heartbeats()

		self.profile.refresh_from_db()
		self.assertEqual(self.profile.status, 'warning')
		self.assertEqual(self.profile.release_quorum_snapshot, 2)


@override_settings(
	EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
	FIELD_ENCRYPTION_KEY='MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=',
)
class TrustedCircleTests(TestCase):
	def setUp(self):
		self.client = APIClient()
		self.owner = User.objects.create_user(
			username='circle-owner@example.com',
			email='circle-owner@example.com',
			password='StrongPass1!',
		)
		UserProfile.objects.create(user=self.owner)
		self.client.force_authenticate(user=self.owner)

	def _invite(self, email, roles):
		return self.client.post('/nominees/', {
			'nominee_name': 'Trusted Person',
			'nominee_email': email,
			'roles': roles,
		}, format='json')

	def _invitation_token(self, email):
		message = next(item.body for item in mail.outbox if email in item.to)
		match = re.search(r'/nominee-invitation/([^\s]+)', message)
		self.assertIsNotNone(match)
		return match.group(1)

	def test_each_role_has_an_independent_explicit_invitation_decision(self):
		response = self._invite(
			'contact@example.com',
			['witness', 'beneficiary'],
		)
		self.assertEqual(response.status_code, 201)
		self.assertEqual(len(mail.outbox), 2)

		roles = {
			role.role: role
			for role in NomineeRole.objects.filter(nominee_id=response.data['id'])
		}
		beneficiary_token = self._invitation_token('contact@example.com')
		invitation_path = f'/api/nominee/confirm/{beneficiary_token}/'

		details = self.client.get(invitation_path)
		self.assertEqual(details.status_code, 200)
		self.assertEqual(details.data['role'], 'beneficiary')
		roles['beneficiary'].refresh_from_db()
		self.assertEqual(roles['beneficiary'].consent_status, 'pending')

		decision = self.client.post(
			invitation_path,
			{'decision': 'accept'},
			format='json',
		)
		self.assertEqual(decision.status_code, 200)
		roles['beneficiary'].refresh_from_db()
		roles['witness'].refresh_from_db()
		self.assertEqual(roles['beneficiary'].consent_status, 'accepted')
		self.assertEqual(roles['witness'].consent_status, 'pending')

		repeated_decision = self.client.post(
			invitation_path,
			{'decision': 'accept'},
			format='json',
		)
		self.assertEqual(repeated_decision.status_code, 200)

	def test_contact_email_cannot_change_without_a_reinvitation_flow(self):
		response = self._invite('contact@example.com', ['beneficiary'])
		self.assertEqual(response.status_code, 201)

		update = self.client.patch(
			f"/nominees/{response.data['id']}/",
			{'nominee_email': 'different@example.com'},
			format='json',
		)

		self.assertEqual(update.status_code, 400)
		self.assertIn('nominee_email', update.data)
		self.assertEqual(
			Nominee.objects.get(pk=response.data['id']).nominee_email,
			'contact@example.com',
		)

	def test_duplicate_contact_email_is_rejected_without_server_error(self):
		first = self._invite('duplicate@example.com', ['witness'])
		self.assertEqual(first.status_code, 201)

		duplicate = self._invite('DUPLICATE@example.com', ['beneficiary'])

		self.assertEqual(duplicate.status_code, 400)
		self.assertIn('nominee_email', duplicate.data)
		self.assertEqual(
			Nominee.objects.filter(user=self.owner, nominee_email__iexact='duplicate@example.com').count(),
			1,
		)

	def test_role_update_rejects_an_email_linked_to_another_beneficiary(self):
		linked = self._invite('shared@example.com', ['beneficiary'])
		self.assertEqual(linked.status_code, 201)

		other_owner = User.objects.create_user(
			username='other-circle-owner@example.com',
			email='other-circle-owner@example.com',
			password='StrongPass1!',
		)
		UserProfile.objects.create(user=other_owner)
		other_contact = Nominee.objects.create(
			user=other_owner,
			nominee_name='Shared Contact',
			nominee_email='shared@example.com',
			nominee_phone='',
			relationship='friend',
		)
		NomineeRole.objects.create(
			nominee=other_contact,
			role='witness',
			consent_status='pending',
		)
		self.client.force_authenticate(user=other_owner)

		response = self.client.patch(
			f'/nominees/{other_contact.id}/',
			{'roles': ['witness', 'beneficiary']},
			format='json',
		)

		self.assertEqual(response.status_code, 400)
		self.assertIn('nominee_email', response.data)
		self.assertFalse(other_contact.roles.filter(role='beneficiary').exists())

	def test_credentials_require_an_accepted_beneficiary_owned_by_the_user(self):
		response = self._invite('pending@example.com', ['beneficiary'])
		self.assertEqual(response.status_code, 201)
		nominee = Nominee.objects.get(pk=response.data['id'])
		payload = {
			'platform': 'Example',
			'platform_url': 'https://example.com',
			'username_on_platform': 'member',
			'email_on_platform': 'member@example.com',
			'password': 'secret-value',
			'assigned_nominee_id': nominee.id,
		}

		pending_serializer = CredentialsSerializer(
			data=payload,
			context={'request': SimpleNamespace(user=self.owner)},
		)
		self.assertFalse(pending_serializer.is_valid())
		self.assertIn('assigned_nominee_id', pending_serializer.errors)

		other_owner = User.objects.create_user(
			username='other-owner@example.com',
			email='other-owner@example.com',
			password='StrongPass1!',
		)
		other_nominee = Nominee.objects.create(
			user=other_owner,
			nominee_name='Other Person',
			nominee_email='other-contact@example.com',
			relationship='friend',
		)
		NomineeRole.objects.create(
			nominee=other_nominee,
			role='beneficiary',
			consent_status='accepted',
		)
		cross_owner_payload = {**payload, 'assigned_nominee_id': other_nominee.id}
		cross_owner_serializer = CredentialsSerializer(
			data=cross_owner_payload,
			context={'request': SimpleNamespace(user=self.owner)},
		)
		self.assertFalse(cross_owner_serializer.is_valid())
		self.assertIn('assigned_nominee_id', cross_owner_serializer.errors)

	def test_accepted_beneficiary_can_receive_a_credential_assignment_without_secret_in_response(self):
		response = self._invite('accepted@example.com', ['beneficiary'])
		token = self._invitation_token('accepted@example.com')
		decision = self.client.post(
			f'/api/nominee/confirm/{token}/',
			{'decision': 'accept'},
			format='json',
		)
		self.assertEqual(decision.status_code, 200)

		response = self.client.post('/api/credentials/', {
			'platform': 'Example',
			'platform_url': 'https://example.com',
			'username_on_platform': 'member',
			'email_on_platform': 'member@example.com',
			'password': 'secret-value',
			'assigned_nominee_id': response.data['id'],
		}, format='json')
		self.assertEqual(response.status_code, 201)
		self.assertNotIn('password', response.data)

	def test_credential_can_be_updated_without_replacing_its_password_or_exposed_secret(self):
		invitation = self._invite('edit-credential@example.com', ['beneficiary'])
		token = self._invitation_token('edit-credential@example.com')
		decision = self.client.post(
			f'/api/nominee/confirm/{token}/',
			{'decision': 'accept'},
			format='json',
		)
		self.assertEqual(decision.status_code, 200)

		credential = Credentials.objects.create(
			user=self.owner,
			platform='Original platform',
			platform_url='https://original.example.com',
			username_on_platform='original-user',
			email_on_platform='original@example.com',
			password='unchanged-secret',
			assigned_nominee=Nominee.objects.get(pk=invitation.data['id']),
		)
		response = self.client.patch(
			f'/api/credentials/{credential.id}/',
			{'platform': 'Updated platform'},
			format='json',
		)

		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.data['platform'], 'Updated platform')
		self.assertNotIn('password', response.data)
		credential.refresh_from_db()
		self.assertEqual(credential.password, 'unchanged-secret')

		delete_response = self.client.delete(f'/api/credentials/{credential.id}/')
		self.assertEqual(delete_response.status_code, 204)
		self.assertFalse(Credentials.objects.filter(pk=credential.id).exists())

	def test_vault_items_require_an_accepted_beneficiary_owned_by_the_user(self):
		response = self._invite('capsule-contact@example.com', ['beneficiary'])
		nominee = Nominee.objects.get(pk=response.data['id'])
		payload = {
			'title': 'Family letter',
			'file': SimpleUploadedFile('letter.pdf', b'example', content_type='application/pdf'),
			'recipient': nominee.id,
			'release_type': 'killswitch',
		}
		serializer = VaultItemSerializer(
			data=payload,
			context={'request': SimpleNamespace(user=self.owner)},
		)
		self.assertFalse(serializer.is_valid())
		self.assertIn('recipient', serializer.errors)

		nominee.roles.filter(role='beneficiary').update(consent_status='accepted')
		payload['file'] = SimpleUploadedFile('letter.pdf', b'example', content_type='application/pdf')
		serializer = VaultItemSerializer(
			data=payload,
			context={'request': SimpleNamespace(user=self.owner)},
		)
		self.assertTrue(serializer.is_valid(), serializer.errors)

	def test_vault_item_release_types_require_their_scheduling_fields(self):
		response = self._invite('release-contact@example.com', ['beneficiary'])
		nominee = Nominee.objects.get(pk=response.data['id'])
		nominee.roles.filter(role='beneficiary').update(consent_status='accepted')

		options = [
			({'release_type': 'scheduled', 'scheduled_date': '2030-01-01'}, True),
			({'release_type': 'scheduled'}, False),
			({
				'release_type': 'recurring',
				'scheduled_date': '2030-01-01',
				'recurring_interval_days': 14,
			}, True),
			({'release_type': 'recurring', 'scheduled_date': '2030-01-01'}, False),
		]
		for release_options, should_be_valid in options:
			payload = {
				'title': 'Family memory',
				'file': SimpleUploadedFile('memory.pdf', b'example', content_type='application/pdf'),
				'recipient': nominee.id,
				**release_options,
			}
			serializer = VaultItemSerializer(
				data=payload,
				context={'request': SimpleNamespace(user=self.owner)},
			)
			self.assertEqual(
				serializer.is_valid(),
				should_be_valid,
				serializer.errors,
			)

	def test_vault_item_schedule_fields_are_retained_when_updating_an_assignment(self):
		response = self._invite('scheduled-contact@example.com', ['beneficiary'])
		nominee = Nominee.objects.get(pk=response.data['id'])
		nominee.roles.filter(role='beneficiary').update(consent_status='accepted')

		for release_type, interval in [('scheduled', None), ('recurring', 14)]:
			instance = SimpleNamespace(
				recipient=nominee,
				release_type=release_type,
				scheduled_date='2030-01-01',
				recurring_interval_days=interval,
			)
			serializer = VaultItemSerializer(
				instance=instance,
				data={'recipient': nominee.id},
				context={'request': SimpleNamespace(user=self.owner)},
				partial=True,
			)
			self.assertTrue(serializer.is_valid(), serializer.errors)

	def test_legacy_ai_assignment_requires_an_accepted_beneficiary(self):
		response = self._invite('ai-contact@example.com', ['beneficiary'])
		nominee = Nominee.objects.get(pk=response.data['id'])
		context = {'request': SimpleNamespace(user=self.owner)}

		serializer = LegacyAIAccessSerializer(
			data={'nominee': nominee.id},
			context=context,
		)
		self.assertFalse(serializer.is_valid())
		self.assertIn('nominee', serializer.errors)

		nominee.roles.filter(role='beneficiary').update(consent_status='accepted')
		serializer = LegacyAIAccessSerializer(
			data={'nominee': nominee.id},
			context=context,
		)
		self.assertTrue(serializer.is_valid(), serializer.errors)

	def test_failed_invitation_delivery_is_reported_and_can_be_retried(self):
		with patch('FYP_app.emails.send_mail', side_effect=OSError('smtp unavailable')):
			response = self._invite('retry@example.com', ['beneficiary'])
		self.assertEqual(response.status_code, 201)
		self.assertFalse(response.data['invitation_sent'])

		role = NomineeRole.objects.get(nominee_id=response.data['id'])
		self.assertIsNone(role.invitation_sent_at)
		with patch('FYP_app.emails.send_mail', return_value=1):
			retry = self.client.post(
				f"/nominees/{response.data['id']}/resend-invitation/",
				{},
				format='json',
			)
		self.assertEqual(retry.status_code, 200)
		self.assertTrue(retry.data['invitation_sent'])
		role.refresh_from_db()
		self.assertIsNotNone(role.invitation_sent_at)

	@override_settings(TEST_RELEASE_TIMER_ENABLED=False)
	def test_trusted_circle_settings_require_two_witnesses_and_freeze_during_warning(self):
		response = self.client.patch(
			'/api/trusted-circle/settings/',
			{'witness_quorum': 1},
			format='json',
		)
		self.assertEqual(response.status_code, 400)

		response = self.client.patch(
			'/api/trusted-circle/settings/',
			{'witness_quorum': 3},
			format='json',
		)
		self.assertEqual(response.status_code, 200)
		self.assertFalse(response.data['ready'])
		self.assertEqual(response.data['accepted_witnesses'], 0)

		profile = self.owner.profile
		profile.status = 'warning'
		profile.release_quorum_snapshot = 3
		profile.save(update_fields=['status', 'release_quorum_snapshot'])
		response = self.client.patch(
			'/api/trusted-circle/settings/',
			{'witness_quorum': 2},
			format='json',
		)
		self.assertEqual(response.status_code, 400)

	@override_settings(TEST_RELEASE_TIMER_ENABLED=True)
	def test_single_witness_quorum_requires_the_local_test_timer(self):
		response = self.client.patch(
			'/api/trusted-circle/settings/',
			{'witness_quorum': 1},
			format='json',
		)
		self.assertEqual(response.status_code, 400)

		profile = self.owner.profile
		profile.timeout_seconds = 10
		profile.save(update_fields=['timeout_seconds'])
		response = self.client.patch(
			'/api/trusted-circle/settings/',
			{'witness_quorum': 1},
			format='json',
		)
		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.data['witness_quorum'], 1)
		self.assertTrue(response.data['single_witness_test_enabled'])


@override_settings(
	FIELD_ENCRYPTION_KEY='MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=',
)
class WitnessQuorumTests(TestCase):
	def setUp(self):
		self.user = User.objects.create_user(
			username='quorum-owner@example.com',
			email='quorum-owner@example.com',
			password='StrongPass1!',
		)
		self.profile = UserProfile.objects.create(
			user=self.user,
			status='warning',
			witness_quorum=2,
			release_quorum_snapshot=2,
		)

	def _witness_role(self, suffix):
		nominee = Nominee.objects.create(
			user=self.user,
			nominee_name=f'Witness {suffix}',
			nominee_email=f'witness{suffix}@example.com',
			relationship='friend',
		)
		return NomineeRole.objects.create(
			nominee=nominee,
			role='witness',
			consent_status='accepted',
			vote_token=uuid.uuid4(),
		)

	def test_two_distinct_witnesses_are_required_and_a_vote_cannot_be_counted_twice(self):
		first = self._witness_role('one')
		self._witness_role('two')
		self._witness_role('three')

		from killswitch.legacy_release import record_witness_vote

		first_vote, status_code = record_witness_vote(first.vote_token, 'death')
		self.assertEqual(status_code, 200)
		self.assertEqual(first_vote['status'], 'warning')
		self.profile.refresh_from_db()
		self.assertEqual(self.profile.status, 'warning')

		replayed_vote, status_code = record_witness_vote(first.vote_token, 'death')
		self.assertEqual(status_code, 200)
		self.assertEqual(replayed_vote['message'], 'Your vote has already been recorded.')
		self.assertEqual(
			NomineeRole.objects.filter(
				nominee__user=self.user,
				vote='death',
			).count(),
			1,
		)

		second = NomineeRole.objects.exclude(pk=first.pk).first()
		final_vote, status_code = record_witness_vote(second.vote_token, 'death')
		self.assertEqual(status_code, 200)
		self.assertEqual(final_vote['status'], 'released')
		self.profile.refresh_from_db()
		self.assertEqual(self.profile.status, 'released')

	def test_unaccepted_or_insufficient_witnesses_cannot_release_assets(self):
		accepted = self._witness_role('accepted')
		pending = self._witness_role('pending')
		pending.consent_status = 'pending'
		pending.save(update_fields=['consent_status'])
		from killswitch.legacy_release import record_witness_vote

		data, status_code = record_witness_vote(accepted.vote_token, 'death')
		self.assertEqual(status_code, 200)
		self.assertEqual(data['status'], 'warning')
		self.assertEqual(data['eligible_witnesses'], 1)

		data, status_code = record_witness_vote(pending.vote_token, 'death')
		self.assertEqual(status_code, 404)
		self.assertEqual(data['error'], 'This witness link is invalid or expired.')
		self.profile.refresh_from_db()
		self.assertEqual(self.profile.status, 'warning')

	@override_settings(TEST_RELEASE_TIMER_ENABLED=True)
	def test_one_accepted_witness_releases_assigned_assets_in_local_test_mode(self):
		self.profile.timeout_seconds = 10
		self.profile.witness_quorum = 1
		self.profile.release_quorum_snapshot = 1
		self.profile.save(update_fields=[
			'timeout_seconds',
			'witness_quorum',
			'release_quorum_snapshot',
		])

		beneficiary = Nominee.objects.create(
			user=self.user,
			nominee_name='Test Beneficiary',
			nominee_email='test-beneficiary@example.com',
			relationship='friend',
		)
		NomineeRole.objects.create(
			nominee=beneficiary,
			role='beneficiary',
			consent_status='accepted',
		)
		credential = Credentials.objects.create(
			user=self.user,
			platform='Test platform',
			platform_url='https://test.example.com',
			username_on_platform='test-user',
			email_on_platform='test@example.com',
			password='secret',
			assigned_nominee=beneficiary,
		)
		witness = self._witness_role('single')
		media_dir = tempfile.TemporaryDirectory()
		self.addCleanup(media_dir.cleanup)

		with override_settings(MEDIA_ROOT=media_dir.name):
			vault_item = VaultItem.objects.create(
				user=self.user,
				title='Test release file',
				file=SimpleUploadedFile('test-release.txt', b'test data'),
				recipient=beneficiary,
				release_type='killswitch',
			)

			from killswitch.legacy_release import record_witness_vote

			result, status_code = record_witness_vote(witness.vote_token, 'death')
			vault_item.refresh_from_db()

		self.assertEqual(status_code, 200)
		self.assertEqual(result['status'], 'released')
		self.assertEqual(result['required_witnesses'], 1)
		credential.refresh_from_db()
		self.assertEqual(credential.status, 'released')
		self.assertTrue(vault_item.is_sent)

	@override_settings(TEST_RELEASE_TIMER_ENABLED=False)
	def test_local_single_witness_snapshot_cannot_release_outside_test_mode(self):
		self.profile.timeout_seconds = 10
		self.profile.witness_quorum = 1
		self.profile.release_quorum_snapshot = 1
		self.profile.save(update_fields=[
			'timeout_seconds',
			'witness_quorum',
			'release_quorum_snapshot',
		])
		witness = self._witness_role('local-only')

		from killswitch.legacy_release import record_witness_vote

		result, status_code = record_witness_vote(witness.vote_token, 'death')
		self.profile.refresh_from_db()
		self.assertEqual(status_code, 200)
		self.assertEqual(result['status'], 'warning')
		self.assertEqual(result['required_witnesses'], 2)
		self.assertEqual(self.profile.status, 'warning')

	def test_death_quorum_releases_only_assets_assigned_to_accepted_beneficiaries(self):
		accepted_nominee = Nominee.objects.create(
			user=self.user,
			nominee_name='Accepted Beneficiary',
			nominee_email='accepted-beneficiary@example.com',
			relationship='friend',
		)
		NomineeRole.objects.create(
			nominee=accepted_nominee,
			role='beneficiary',
			consent_status='accepted',
		)
		pending_nominee = Nominee.objects.create(
			user=self.user,
			nominee_name='Pending Beneficiary',
			nominee_email='pending-beneficiary@example.com',
			relationship='friend',
		)
		NomineeRole.objects.create(
			nominee=pending_nominee,
			role='beneficiary',
			consent_status='pending',
		)
		accepted_credential = Credentials.objects.create(
			user=self.user,
			platform='Accepted platform',
			platform_url='https://accepted.example.com',
			username_on_platform='accepted',
			email_on_platform='accepted@example.com',
			password='secret',
			assigned_nominee=accepted_nominee,
		)
		pending_credential = Credentials.objects.create(
			user=self.user,
			platform='Pending platform',
			platform_url='https://pending.example.com',
			username_on_platform='pending',
			email_on_platform='pending@example.com',
			password='secret',
			assigned_nominee=pending_nominee,
		)
		first = self._witness_role('death-one')
		second = self._witness_role('death-two')

		from killswitch.legacy_release import record_witness_vote

		record_witness_vote(first.vote_token, 'death')
		result, status_code = record_witness_vote(second.vote_token, 'death')
		self.assertEqual(status_code, 200)
		self.assertEqual(result['status'], 'released')
		accepted_credential.refresh_from_db()
		pending_credential.refresh_from_db()
		self.assertEqual(accepted_credential.status, 'released')
		self.assertEqual(pending_credential.status, 'locked')

	def test_death_quorum_releases_only_vault_items_using_confirmed_passing(self):
		beneficiary = Nominee.objects.create(
			user=self.user,
			nominee_name='Accepted Beneficiary',
			nominee_email='accepted-beneficiary@example.com',
			relationship='friend',
		)
		NomineeRole.objects.create(
			nominee=beneficiary,
			role='beneficiary',
			consent_status='accepted',
		)
		media_dir = tempfile.TemporaryDirectory()
		self.addCleanup(media_dir.cleanup)

		with override_settings(MEDIA_ROOT=media_dir.name):
			killswitch_item = VaultItem.objects.create(
				user=self.user,
				title='Release after confirmed passing',
				file=SimpleUploadedFile('passing.txt', b'example'),
				recipient=beneficiary,
				release_type='killswitch',
			)
			scheduled_item = VaultItem.objects.create(
				user=self.user,
				title='Release on a date',
				file=SimpleUploadedFile('scheduled.txt', b'example'),
				recipient=beneficiary,
				release_type='scheduled',
				scheduled_date='2030-01-01',
			)
			recurring_item = VaultItem.objects.create(
				user=self.user,
				title='Release on a schedule',
				file=SimpleUploadedFile('recurring.txt', b'example'),
				recipient=beneficiary,
				release_type='recurring',
				scheduled_date='2030-01-01',
				recurring_interval_days=14,
			)
			first = self._witness_role('vault-one')
			second = self._witness_role('vault-two')

			from killswitch.legacy_release import record_witness_vote

			record_witness_vote(first.vote_token, 'death')
			result, status_code = record_witness_vote(second.vote_token, 'death')

			self.assertEqual(status_code, 200)
			self.assertEqual(result['status'], 'released')
			killswitch_item.refresh_from_db()
			scheduled_item.refresh_from_db()
			recurring_item.refresh_from_db()
			self.assertTrue(killswitch_item.is_sent)
			self.assertFalse(scheduled_item.is_sent)
			self.assertFalse(recurring_item.is_sent)


@override_settings(
	FIELD_ENCRYPTION_KEY='MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=',
)
class ReleasedCapsuleAccessTests(TestCase):
	def setUp(self):
		self.media_dir = tempfile.TemporaryDirectory()
		override = override_settings(MEDIA_ROOT=self.media_dir.name)
		override.enable()
		self.addCleanup(override.disable)
		self.addCleanup(self.media_dir.cleanup)

		self.owner = User.objects.create_user(
			username='capsule-owner@example.com',
			email='capsule-owner@example.com',
			password='StrongPass1!',
		)
		UserProfile.objects.create(user=self.owner, status='released')
		self.beneficiary = User.objects.create_user(
			username='capsule-beneficiary@example.com',
			email='capsule-beneficiary@example.com',
			password='StrongPass1!',
		)
		self.nominee = Nominee.objects.create(
			user=self.owner,
			nominee_name='Capsule Beneficiary',
			nominee_email=self.beneficiary.email,
			relationship='friend',
			login_account=self.beneficiary,
		)
		NomineeRole.objects.create(
			nominee=self.nominee,
			role='beneficiary',
			consent_status='accepted',
		)
		self.item = VaultItem.objects.create(
			user=self.owner,
			title='Private letter',
			file=SimpleUploadedFile('letter.pdf', b'private contents', content_type='application/pdf'),
			recipient=self.nominee,
			is_sent=True,
		)
		self.client = APIClient()

	def test_download_requires_an_accepted_assignee_and_released_capsule(self):
		self.client.force_authenticate(user=self.beneficiary)
		response = self.client.get(f'/my-assets/capsules/{self.item.id}/file/')
		self.assertEqual(response.status_code, 200)
		self.assertIn('attachment', response['Content-Disposition'])
		self.assertEqual(b''.join(response.streaming_content), b'private contents')

		self.item.is_sent = False
		self.item.save(update_fields=['is_sent'])
		response = self.client.get(f'/my-assets/capsules/{self.item.id}/file/')
		self.assertEqual(response.status_code, 404)

	def test_vault_file_url_is_not_exposed_or_served_as_public_media(self):
		self.client.force_authenticate(user=self.owner)
		response = self.client.get('/vault-items/')
		self.assertEqual(response.status_code, 200)
		self.assertNotIn('file', response.data[0])

		response = self.client.get('/media/vault_files/letter.pdf')
		self.assertEqual(response.status_code, 404)

	def test_beneficiary_receives_only_released_assigned_credentials(self):
		released = Credentials.objects.create(
			user=self.owner,
			status='released',
			platform='Email',
			platform_url='https://mail.example.com',
			username_on_platform='beneficiary-user',
			email_on_platform='beneficiary@example.com',
			password='released-secret',
			assigned_nominee=self.nominee,
		)
		locked = Credentials.objects.create(
			user=self.owner,
			status='locked',
			platform='Cloud Storage',
			platform_url='https://cloud.example.com',
			username_on_platform='private-user',
			email_on_platform='private@example.com',
			password='still-locked-secret',
			assigned_nominee=self.nominee,
		)
		self.client.force_authenticate(user=self.beneficiary)

		response = self.client.get('/my-assets/')

		self.assertEqual(response.status_code, 200)
		self.assertEqual(len(response.data['credentials']), 1)
		self.assertEqual(response.data['credentials'][0]['id'], released.id)
		self.assertEqual(response.data['credentials'][0]['password'], 'released-secret')
		self.assertNotIn(locked.id, [
			item['id'] for item in response.data['credentials']
		])

		self.client.force_authenticate(user=self.owner)
		unauthorized_response = self.client.get('/my-assets/')
		self.assertEqual(unauthorized_response.status_code, 404)

	def test_owner_can_download_their_private_capsule_only_before_release(self):
		profile = self.owner.profile
		profile.status = 'active'
		profile.save(update_fields=['status'])
		self.item.is_sent = False
		self.item.save(update_fields=['is_sent'])

		self.client.force_authenticate(user=self.owner)
		response = self.client.get(f'/my-assets/capsules/{self.item.id}/file/')
		self.assertEqual(response.status_code, 200)
		self.assertEqual(b''.join(response.streaming_content), b'private contents')
