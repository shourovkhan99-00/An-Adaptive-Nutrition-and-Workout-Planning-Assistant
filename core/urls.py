from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    # --- authentication ---
    path("login/", auth_views.LoginView.as_view(redirect_authenticated_user=True), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("signup/", views.signup, name="signup"),
    # --- internal pages (all require login) ---
    path("", views.dashboard, name="dashboard"),
    path("profile/", views.profile_view, name="profile"),
    path("meals/log/", views.meal_log, name="meal_log"),
    path("meals/search/", views.food_search, name="food_search"),
    path("meals/save/", views.meal_save, name="meal_save"),
    path("meals/quick-add/", views.meal_quick_add, name="meal_quick_add"),
    path("meals/<int:pk>/delete/", views.meal_delete, name="meal_delete"),
    path("meals/custom-food/", views.custom_food_add, name="custom_food_add"),
    path("workouts/", views.workouts, name="workouts"),
    path("workouts/toggle/", views.workout_toggle, name="workout_toggle"),
    path("workouts/complete-all/", views.workout_complete_all, name="workout_complete_all"),
    path("workouts/<int:pk>/delete/", views.workout_delete, name="workout_delete"),
    path("progress/", views.progress, name="progress"),
    path("progress/<int:pk>/delete/", views.weight_delete, name="weight_delete"),
]
