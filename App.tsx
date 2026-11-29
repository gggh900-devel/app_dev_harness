import {Text, View} from 'react-native';

// Keep App as the root screen and show only REACT_PROJ_NAME.
// Song identification, the media queue, and conversion are removed.
// index.js and the render test still load this default export.

function App() {

  // Paint the REACT_PROJ_NAME string and nothing else.
  // View is the only container on the screen.
  // Text holds the visible label.

  return (

    // Place the label in one view with no style or handler.
    // The text node is the only child.
    // No list, picker, or native module is mounted.

    <View>
      <Text>{process.env.REACT_PROJ_NAME}</Text>
    </View>
  );
}

export default App;
