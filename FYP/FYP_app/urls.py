from django.urls import path
from . import views
from rest_framework.routers import DefaultRouter
from .views import (
    LegacyAIAccessViewSet,
    NomineeRoleViewSet,
    NomineeViewSet,
    TrustedCircleSettingsView,
    VaultItemViewSet,
    set_password_view,
    MyReleasedAssetsView,
    MyReleasedCapsuleFileView,
)

router = DefaultRouter()
router.register('nominee-roles', NomineeRoleViewSet, basename='nominee-role')
router.register('nominees', NomineeViewSet, basename='nominee')
router.register('vault-items', VaultItemViewSet, basename='vault-item')
router.register('legacy-ai-access', LegacyAIAccessViewSet, basename='legacy-ai-access')


urlpatterns = [
    # Auth
    path('api/register/', views.register_view, name='register'),
    path('api/register/verify/', views.verify_registration_otp, name='verify-registration'),
    path('api/register/resend-code/', views.resend_registration_otp, name='resend-registration-code'),
    path('api/nominee/confirm/<str:token>/', views.confirm_nominee, name='confirm-nominee'),
    path('api/trusted-circle/settings/', TrustedCircleSettingsView.as_view(), name='trusted-circle-settings'),
    path('api/login/', views.LoginView.as_view(), name='login'),
    path('api/logout/', views.logout_view, name='logout'),
    path('api/onboarding/complete/', views.complete_onboarding, name='complete-onboarding'),
    
    # User
    path('api/user/', views.UserDetailView.as_view(), name='user-detail'),
    path('api/user/settings/', views.UserProfileSettingsView.as_view(), name='user-profile-settings'),
    path('api/user/edit/', views.edit_user, name='edit-user'),
    path('api/user/delete/', views.delete_user, name='delete-user'),
    path('api/user/change-password/', views.ChangePasswordView.as_view(), name='change-password'),
    path('api/password-reset/', views.PasswordResetRequestView.as_view(), name='password-reset-request'),
    path('api/set-password/<uidb64>/<token>/', set_password_view, name='set-password-api'),
    
    # Credentials
    path('api/credentials/', views.CredentialsListView.as_view(), name='credentials'),
    path('api/credentials/<int:pk>/', views.CredentialsDetailView.as_view(), name='credential-detail'),
    
    # StayAlive
    path('api/stay-alive/', views.stay_alive, name='stay-alive'),

    #Set Password
    path('set-password/<uidb64>/<token>/', set_password_view, name='set-password'),

    #Nominee gets data
    path('my-assets/', MyReleasedAssetsView.as_view(), name='my-released-assets'),
    path('my-assets/capsules/<int:pk>/file/', MyReleasedCapsuleFileView.as_view(), name='my-released-capsule-file'),


]
urlpatterns += router.urls
