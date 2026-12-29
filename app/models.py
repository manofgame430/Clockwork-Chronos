from django.contrib.auth.models import AbstractUser
from django.db import models

class User(AbstractUser):
    # Main Clockwork Chronos user account.
    # Every person on Clockwork Chronos has one account.
    # Project-specific roles will be handled separately.
    
    email = models.EmailField(unique=True, verbose_name="Email address")

    def __str__(self):
        return self.username


class UserProfile(models.Model):
    # Additional information associated with a Clockwork Chronos account.
    user = models.OneToOneField("User", on_delete=models.CASCADE, related_name="profile")
    display_name = models.CharField(max_length=100, blank=True)
    bio = models.TextField(blank=True)
    website = models.URLField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username}'s profile"
