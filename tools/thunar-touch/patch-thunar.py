#!/usr/bin/env python3
"""Apply a touch-only context-menu patch to the Debian Thunar source."""
from pathlib import Path
import re,sys

MARK='TABLETOS_THUNAR_TOUCH_V1'
CALLBACK=r'''/* TABLETOS_THUNAR_TOUCH_V1: use the native selection and menu machinery.
 * GTK cancels the gesture on movement/release; no system input injection. */
static void
tabletos_touch_context_pressed (GtkGestureLongPress *gesture,
                               gdouble x, gdouble y,
                               ThunarStandardView *standard_view)
{
  GtkWidget *view = gtk_event_controller_get_widget (GTK_EVENT_CONTROLLER (gesture));
  GtkWidget *window = gtk_widget_get_toplevel (GTK_WIDGET (standard_view));
  ThunarStandardViewClass *klass = THUNAR_STANDARD_VIEW_GET_CLASS (standard_view);
  GdkEventSequence *sequence = gtk_gesture_single_get_current_sequence (GTK_GESTURE_SINGLE (gesture));
  const GdkEvent *last;
  GdkEvent *trigger;
  GtkTreePath *path = NULL;
  GList *selected, *lp;
  gboolean already_selected = FALSE;
  gint bx, by;

  if (sequence == NULL || !THUNAR_IS_WINDOW (window) || standard_view->loading ||
      standard_view->priv->drag_timer_id != 0 || standard_view->priv->drag_timer_event != NULL)
    return;
  last = gtk_gesture_get_last_event (GTK_GESTURE (gesture), sequence);
  if (last == NULL || (last->type != GDK_TOUCH_BEGIN && last->type != GDK_TOUCH_UPDATE))
    return;

  /* GtkTreeView's hit test expects bin-window coordinates; do not intercept headers. */
  if (GTK_IS_TREE_VIEW (view))
    {
      if (gdk_event_get_window (last) != gtk_tree_view_get_bin_window (GTK_TREE_VIEW (view)))
        return;
      gtk_tree_view_convert_widget_to_bin_window_coords (GTK_TREE_VIEW (view), (gint) x, (gint) y, &bx, &by);
      gtk_tree_view_get_path_at_pos (GTK_TREE_VIEW (view), bx, by, &path, NULL, NULL, NULL);
    }
  else
    {
      gdouble ex, ey;
      if (!gdk_event_get_coords (last, &ex, &ey)) return;
      path = klass->get_path_at_pos (standard_view, (gint) ex, (gint) ey);
    }

  trigger = gdk_event_copy (last);
  if (!gtk_gesture_set_sequence_state (GTK_GESTURE (gesture), sequence, GTK_EVENT_SEQUENCE_CLAIMED))
    {
      if (path != NULL) gtk_tree_path_free (path);
      gdk_event_free (trigger);
      return;
    }

  thunar_window_focus_view (THUNAR_WINDOW (window), GTK_WIDGET (standard_view));
  selected = klass->get_selected_items (standard_view);
  for (lp = selected; lp != NULL && path != NULL; lp = lp->next)
    if (gtk_tree_path_compare (lp->data, path) == 0)
      already_selected = TRUE;
  g_list_free_full (selected, (GDestroyNotify) gtk_tree_path_free);
  if (!already_selected)
    {
      klass->unselect_all (standard_view);
      if (path != NULL) klass->select_path (standard_view, path);
    }
  if (path != NULL) gtk_tree_path_free (path);

  /* The existing menu runner accepts a saved GdkEvent and owns its cleanup. */
  standard_view->priv->drag_timer_event = trigger;
  thunar_standard_view_context_menu (standard_view);
}


'''
INSTALL=r'''  /* TABLETOS_THUNAR_TOUCH_V1: installed only on the real file view. */
  {
    GtkGesture *touch_context = gtk_gesture_long_press_new (view);
    gtk_widget_add_events (view, GDK_TOUCH_MASK);
    gtk_gesture_single_set_touch_only (GTK_GESTURE_SINGLE (touch_context), TRUE);
    gtk_event_controller_set_propagation_phase (GTK_EVENT_CONTROLLER (touch_context), GTK_PHASE_CAPTURE);
    g_signal_connect_object (touch_context, "pressed", G_CALLBACK (tabletos_touch_context_pressed), standard_view, 0);
    g_object_set_data_full (G_OBJECT (view), "tabletos-touch-context", touch_context, g_object_unref);
  }
'''

def patch(text):
    if MARK in text:
        if text.count(MARK)!=2 or text.count('gtk_gesture_long_press_new (view)')!=1:
            raise ValueError('Partial touch patch')
        return text
    pattern=r'(?m)^static GObject \*\s*\n\s*thunar_standard_view_constructor\s*\([^;{}]*\)\s*\n\{'
    matches=list(re.finditer(pattern,text))
    if len(matches)!=1: raise ValueError('Unknown constructor source layout')
    m=matches[0]; text=text[:m.start()]+CALLBACK+text[m.start():]
    # Scope the insertion to the constructor, not the unrelated lookups of the same child.
    m=list(re.finditer(pattern,text))[0]
    pos=text.find('  view = gtk_bin_get_child (GTK_BIN (object));',m.end())
    if pos<0 or pos-m.end()>6000: raise ValueError('Missing actual view child')
    end=text.index('\n',pos)+1
    return text[:end]+INSTALL+text[end:]

if __name__=='__main__':
    p=Path(sys.argv[1])/'thunar/thunar-standard-view.c'
    s=p.read_text(); out=patch(s); assert patch(out)==out
    p.write_text(out); print('PASS: native touch-only Thunar patch applied')
